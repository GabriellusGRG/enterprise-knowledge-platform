"""Export a deliberately bounded public projection of this synthetic lab."""

import base64
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.encoders import jsonable_encoder

from .db import connect, original_key
from .objects import Objects
from .queries import Knowledge
from .sources import SEED


def public_timestamps(row, *fields):
    """Replace runtime timestamps with stable demo times."""
    row = dict(row)
    for index, field in enumerate(fields):
        if row[field] is not None:
            epoch = datetime(2026, 10, 25, 9, tzinfo=timezone.utc)
            row[field] = (epoch + timedelta(seconds=row["id"] * 7 + index)).isoformat()
    return row


def export(path: Path):
    path = path.resolve()
    objects = Objects()
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        k = Knowledge(db, "auditor")
        customers, assets, orders, documents = k.customers(), k.assets(), k.orders(), k.documents()
        data = {
            "seed": SEED, "overview": k.overview(), "customers": customers, "assets": assets,
            "sites": k.sites(), "work_orders": orders, "documents": documents,
            "jobs": [public_timestamps(row, "started_at", "finished_at") for row in k.jobs()],
            "review": [public_timestamps(row, "observed_at") for row in k.review()],
            "audit": [public_timestamps(row, "occurred_at") for row in k.events(500)],
            "customerDetails": {row["id"]: row | {"contacts": k.contacts(row["id"]), "locations": k.sites(row["id"])}
                                for row in customers},
            "assetDetails": {row["id"]: row | {"work_orders": k.orders(asset=row["id"])} for row in assets},
            "orderDetails": {row["id"]: row | k.order_details(row["id"]) for row in orders},
            "documentSources": {row["version_id"]: [public_timestamps(source, "observed_at")
                                                   for source in k.sources(row["version_id"])] for row in documents},
            "originals": {row["version_id"]: base64.b64encode(
                objects.read(original_key(row["sha256"]))).decode("ascii") for row in documents},
        }
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(jsonable_encoder(data), sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n",
                    encoding="utf-8")
    temp.replace(path)
    return {"customers": len(customers), "orders": len(orders), "versions": len(documents)}
