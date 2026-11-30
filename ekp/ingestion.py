"""Read-only source acquisition and atomic publication of individual observations."""

import json
import logging
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Annotated, Literal

import httpx
from psycopg import errors, sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError

from .db import IDENTIFIER, audit, canonical, maintenance, original_key, sha
from .extraction import Rejected, extract
from .objects import EXTRACTOR, MAX_FILE
from .sources import SYSTEMS

LOG = logging.getLogger(__name__)
Id = Annotated[str, StringConstraints(pattern=IDENTIFIER)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]


class Customer(BaseModel):
    name: Label
    branch: Literal["coast", "ridge"]
    segment: Label


class Contact(BaseModel):
    customer_id: Id
    label: Label
    responsibility: Label


class Site(BaseModel):
    customer_id: Id
    name: Label
    locality: Label


class Asset(BaseModel):
    site_id: Id
    label: Label
    kind: Label
    model: Label


class Technician(BaseModel):
    label: Label
    specialty: Label


class Order(BaseModel):
    asset_id: Id
    title: Label
    status: Literal["scheduled", "active", "closed"]
    service_date: date
    technicians: Annotated[list[Id], Field(max_length=12)]


class Communication(BaseModel):
    work_order_id: Id
    channel: Label
    subject: Label
    body: Note
    sent_at: datetime


class Attachment(BaseModel):
    document_id: Id
    title: Label
    filename: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9.-]{0,94}\.[a-z0-9]{1,8}$")]
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    work_order_id: Id | None = None
    asset_id: Id | None = None
    asset_label: Label | None = None


class Observation(BaseModel):
    kind: Literal["customers", "contacts", "sites", "assets", "technicians", "work_orders",
                  "communications", "attachment"]
    external_id: Id
    revision: Annotated[int, Field(strict=True, ge=1, le=2147483647)]
    data: dict


MODELS = {
    "customers": Customer, "contacts": Contact, "sites": Site, "assets": Asset,
    "technicians": Technician, "work_orders": Order, "communications": Communication,
}
CONTRACTS = {
    "erp": ("customers", "contacts", "sites", "assets"),
    "field": ("technicians", "work_orders"),
    "archive": ("attachment",),
    "mailbox": ("communications", "attachment"),
}
PRIORITY = {kind: index for index, kind in enumerate((*MODELS, "attachment"))}
MANIFEST = TypeAdapter(Annotated[list[Observation], Field(max_length=1000)])


@dataclass
class Outcome:
    state: str
    reason: str | None = None
    digest: str | None = None
    byte_count: int | None = None
    format: str | None = None
    version: int | None = None
    work_order: str | None = None
    candidates: list[str] = field(default_factory=list)
    duplicate: bool = False


class SourceUnavailable(RuntimeError):
    pass


def fetch(client, path, limit, retry_log):
    for attempt in range(1, 4):
        try:
            with client.stream("GET", path, headers={"X-Lab-Attempt": str(attempt)}) as response:
                if response.status_code not in (429, 500, 502, 503, 504):
                    response.raise_for_status()
                    body = bytearray()
                    for block in response.iter_bytes(chunk_size=16384):
                        body.extend(block)
                        if len(body) > limit:
                            raise Rejected("response_too_large")
                    return bytes(body)
                retry_log(attempt, str(response.status_code))
        except httpx.TransportError:
            retry_log(attempt, "transport")
        if attempt < 3:
            time.sleep(0.1 * 2 ** (attempt - 1))
    raise SourceUnavailable("Source retry budget exhausted")


def project(db, item):
    try:
        data = MODELS[item.kind].model_validate(item.data).model_dump()
        technicians = data.pop("technicians", None)
        columns = list(data)
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = excluded.{}").format(sql.Identifier(col), sql.Identifier(col)) for col in columns
        )
        with db.transaction():
            query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (id) DO UPDATE SET {}").format(
                sql.Identifier(item.kind), sql.SQL(", ").join(map(sql.Identifier, ["id", *columns])),
                sql.SQL(", ").join(sql.Placeholder() for _ in range(len(columns) + 1)), assignments,
            )
            db.execute(query, (item.external_id, *data.values()))
            if technicians is not None:
                db.execute("DELETE FROM assignments WHERE work_order_id = %s", (item.external_id,))
                for index, technician in enumerate(dict.fromkeys(technicians)):
                    db.execute("INSERT INTO assignments VALUES (%s, %s, %s)",
                               (item.external_id, technician, "lead" if index == 0 else "support"))
    except ValidationError:
        return Outcome("quarantined", "incomplete_or_invalid_record")
    except errors.ForeignKeyViolation:
        return Outcome("review", "missing_reference")
    return Outcome("published")


def association(db, meta):
    if meta.work_order_id:
        order = db.execute(
            """SELECT w.id, w.asset_id, a.label FROM work_orders w JOIN assets a ON a.id = w.asset_id
               WHERE w.id = %s""", (meta.work_order_id,)
        ).fetchone()
        if not order:
            return None, "missing_work_order", []
        if (meta.asset_id and meta.asset_id != order["asset_id"]) or (
                meta.asset_label and meta.asset_label != order["label"]):
            return None, "contradictory_asset", []
        return order["id"], None, []
    # An asset label or ID is a hint, never a substitute for an explicit order.
    candidates = [row["id"] for row in db.execute(
        """SELECT w.id FROM work_orders w JOIN assets a ON a.id = w.asset_id
           WHERE (%s::text IS NOT NULL OR %s::text IS NOT NULL)
             AND (%s::text IS NULL OR a.id = %s) AND (%s::text IS NULL OR a.label = %s)
           ORDER BY w.id""",
        (meta.asset_id, meta.asset_label, meta.asset_id, meta.asset_id, meta.asset_label, meta.asset_label),
    )]
    return None, ("ambiguous_asset" if len(candidates) > 1 else "missing_work_order"), candidates


def publish(db, objects, meta, out, content):
    out.duplicate = db.execute(
        "SELECT 1 FROM source_records WHERE sha256 = %s LIMIT 1", (out.digest,)
    ).fetchone() is not None
    derived_key = f"derived/{EXTRACTOR}/{out.format}/{out.digest}.txt"
    objects.preserve(derived_key, content.encode())
    db.execute("INSERT INTO documents VALUES (%s, %s) ON CONFLICT DO NOTHING",
               (meta.document_id, meta.title))
    db.execute(
        """INSERT INTO document_versions (document_id, sha256, format, byte_count, derivative_key, content)
           VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
        (meta.document_id, out.digest, out.format, out.byte_count, derived_key, content),
    )
    version = db.execute(
        "SELECT id, format FROM document_versions WHERE document_id = %s AND sha256 = %s",
        (meta.document_id, out.digest),
    ).fetchone()
    if version["format"] != out.format:
        raise ValueError("Conflicting format for existing document version")
    out.version = version["id"]
    out.state = "published"
    return out


def acquire(db, objects, client, system, item, retry_log):
    out = Outcome("quarantined")
    try:
        meta = Attachment.model_validate(item.data)
        raw = fetch(client, f"/v1/{system}/attachments/{item.external_id}", MAX_FILE, retry_log)
        out.digest, out.byte_count = sha(raw), len(raw)
        objects.preserve(original_key(out.digest), raw)
        if out.digest != meta.sha256:
            raise Rejected("checksum_mismatch")
        out.format, content = extract(meta.filename, raw)
        out.work_order, out.reason, out.candidates = association(db, meta)
        if out.reason:
            out.state = "review"
            return out
        return publish(db, objects, meta, out, content)
    except Rejected as error:
        out.reason = str(error)
    except ValidationError:
        out.reason = "invalid_attachment_metadata"
    except httpx.HTTPStatusError as error:
        if error.response.status_code != 404:
            raise
        out.reason = "attachment_unavailable"
    return out


def previous(db, system, item):
    return db.execute(
        """SELECT id, revision, payload_sha256, state, reason FROM source_records
           WHERE system = %s AND kind = %s AND external_id = %s AND active""",
        (system, item.kind, item.external_id),
    ).fetchone()


def record_observation(db, objects, client, job, system, item):
    old = previous(db, system, item)
    digest = sha(canonical(item.data))
    if old and item.revision <= old["revision"]:
        known = db.execute(
            """SELECT id, payload_sha256 FROM source_records
               WHERE system = %s AND kind = %s AND external_id = %s AND revision = %s""",
            (system, item.kind, item.external_id, item.revision),
        ).fetchone()
        if known and known["payload_sha256"] != digest:
            audit(db, "ingestion", "source_revision_conflict", job=job, source=known["id"])
            return "revision_conflict"
        return "unchanged" if item.revision == old["revision"] else "stale"

    retries = []

    def retry(attempt, reason):
        retries.append((attempt, reason))

    def audit_retries():
        for attempt, reason in retries:
            audit(db, "ingestion", "source_retry", job=job, system=system,
                  external_id=item.external_id, attempt=attempt, reason=reason)

    # A failed upstream fetch preserves both the current observation and its retry evidence.
    try:
        with db.transaction():
            out = (acquire(db, objects, client, system, item, retry) if item.kind == "attachment"
                   else project(db, item))
    except Exception:
        audit_retries()
        db.commit()
        raise
    with db.transaction():
        audit_retries()
        if old:
            db.execute("UPDATE source_records SET active = false WHERE id = %s", (old["id"],))
        source = db.execute(
            """INSERT INTO source_records
               (system, kind, external_id, revision, payload, payload_sha256, job_id, active, state,
                reason, sha256, byte_count, format, document_version_id, work_order_id, candidates)
               VALUES (%s, %s, %s, %s, %s, %s, %s, true, %s, %s, %s, %s, %s, %s, %s, %s)
               RETURNING id""",
            (system, item.kind, item.external_id, item.revision, Jsonb(item.data), digest, job, out.state,
             out.reason, out.digest, out.byte_count, out.format, out.version, out.work_order, out.candidates),
        ).fetchone()["id"]
        event = "duplicate_linked" if out.duplicate else f"record_{out.state}"
        audit(db, "ingestion", event, job=job, source=source, kind=item.kind, reason=out.reason)
        if old:
            audit(db, "ingestion", "revision_superseded", job=job, source=source, previous=old["id"])
    return "duplicate" if out.duplicate else out.state


def run_ingestion(db, objects, source_url):
    with maintenance(db):
        interrupted = db.execute(
            """UPDATE ingestion_jobs SET state = 'interrupted', finished_at = now(), error_code = 'worker_exit'
               WHERE state = 'running' RETURNING id"""
        )
        for row in interrupted:
            audit(db, "ingestion", "job_interrupted", job=row["id"])
        job = db.execute("INSERT INTO ingestion_jobs (state) VALUES ('running') RETURNING id").fetchone()["id"]
        audit(db, "ingestion", "job_started", job=job)
        db.commit()
        counts = Counter()
        try:
            with httpx.Client(base_url=source_url, timeout=5, trust_env=False) as client:
                items = []
                for system in SYSTEMS:
                    def retry(attempt, reason):
                        audit(db, "ingestion", "source_retry", job=job, system=system, attempt=attempt, reason=reason)
                        db.commit()

                    body = fetch(client, f"/v1/{system}/records", 2 * 1024 * 1024, retry)
                    records = MANIFEST.validate_python(json.loads(body)["records"])
                    if any(row.kind not in CONTRACTS[system] for row in records):
                        raise ValueError("Unexpected kind for source system")
                    items.extend((system, row) for row in records)
                items.sort(key=lambda pair: PRIORITY[pair[1].kind])
                for system, item in items:
                    counts[record_observation(db, objects, client, job, system, item)] += 1
                    db.commit()
        except Exception as error:
            db.rollback()
            code = "source_unavailable" if isinstance(error, SourceUnavailable) else "integration_error"
            finish(db, job, "failed", counts, code)
            LOG.error("Ingestion run %s failed (%s)", job, type(error).__name__)
            return {"id": job, "state": "failed", "counts": dict(counts), "error_code": code}
        finish(db, job, "completed", counts)
        return {"id": job, "state": "completed", "counts": dict(counts)}


def finish(db, job, state, counts, code=None):
    db.execute(
        """UPDATE ingestion_jobs SET state = %s, finished_at = now(), counts = %s, error_code = %s
           WHERE id = %s""", (state, Jsonb(dict(counts)), code, job),
    )
    audit(db, "ingestion", f"job_{state}", job=job, counts=dict(counts), error_code=code)
    db.commit()


def resolve(db, objects, source_id, order_id=None):
    with maintenance(db), db.transaction():
        row = db.execute(
            "SELECT * FROM source_records WHERE id = %s AND active AND state = 'review'", (source_id,)
        ).fetchone()
        if not row:
            raise ValueError("No active review entry")
        if order_id is None:
            db.execute("UPDATE source_records SET state = 'dismissed' WHERE id = %s", (source_id,))
            audit(db, "local-reviewer", "review_dismissed", source=source_id)
            return {"id": source_id, "state": "dismissed"}
        if row["kind"] != "attachment" or order_id not in row["candidates"]:
            raise ValueError("Order is outside the recorded candidate set")
        meta = Attachment.model_validate(row["payload"])
        if order_id not in association(db, meta)[2]:
            raise ValueError("Candidate no longer matches current reference data")
        raw = objects.read(original_key(row["sha256"]))
        if sha(raw) != meta.sha256:
            raise ValueError("Original failed integrity check")
        file_format, content = extract(meta.filename, raw)
        out = publish(db, objects, meta, Outcome("review", digest=row["sha256"], format=file_format,
                      byte_count=len(raw), work_order=order_id), content)
        db.execute(
            """UPDATE source_records SET state = 'published', reason = NULL, work_order_id = %s,
               document_version_id = %s WHERE id = %s""", (order_id, out.version, source_id),
        )
        audit(db, "local-reviewer", "review_linked", source=source_id, work_order=order_id)
        return {"id": source_id, "state": "published", "work_order_id": order_id}
