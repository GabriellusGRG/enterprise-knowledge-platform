"""Consistent logical backups and integrity checks for an isolated destination."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from psycopg import sql

from .db import ROOT, connect, maintenance, original_key, sha
from .objects import Objects

KEY = re.compile(r"originals/[0-9a-f]{2}/[0-9a-f]{64}|derived/v[0-9]+/(?:pdf|txt|csv)/[0-9a-f]{64}\.txt")
TABLES = (
    "schema_migrations", "customers", "contacts", "sites", "assets", "technicians", "work_orders",
    "assignments", "communications", "ingestion_jobs", "documents", "document_versions",
    "source_records", "audit_events",
)


def fingerprints(db):
    db.execute("SET LOCAL TIME ZONE 'UTC'")
    result = {}
    for table in TABLES:
        digest = hashlib.sha256()
        query = sql.SQL("SELECT to_jsonb(t)::text AS row FROM {} t ORDER BY to_jsonb(t)::text COLLATE \"C\"").format(
            sql.Identifier(table))
        with db.cursor(name="ekp_fingerprint") as cursor:
            cursor.execute(query)
            count = 0
            for row in cursor:
                digest.update(row["row"].encode() + b"\n")
                count += 1
        result[table] = {"count": count, "sha256": digest.hexdigest()}
    return result


def expected_objects(db):
    result = {}
    for row in db.execute("SELECT DISTINCT sha256 FROM source_records WHERE sha256 IS NOT NULL"):
        result[original_key(row["sha256"])] = row["sha256"]
    for row in db.execute("SELECT DISTINCT derivative_key, content FROM document_versions"):
        result[row["derivative_key"]] = sha(row["content"].encode())
    return result


def pg_tool(db, command, *args):
    info = db.info
    # Secrets stay in the child environment, outside argv and the backup archive.
    env = os.environ | {"PGHOST": info.host, "PGPORT": str(info.port), "PGDATABASE": info.dbname,
                        "PGUSER": info.user, "PGPASSWORD": info.password, "PGCONNECT_TIMEOUT": "5"}
    subprocess.run([command, *args], env=env, check=True)


def local(directory):
    path = directory.expanduser().resolve()
    if path == ROOT or ROOT in path.parents:
        raise ValueError("Store backups outside the working tree")
    return path


def file_digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def object_path(bundle, key):
    if not KEY.fullmatch(key):
        raise ValueError("Unexpected object key")
    path = bundle / "objects" / key
    if not path.resolve().is_relative_to(bundle / "objects") or any(
        part.is_symlink() for part in (path, *path.parents) if part.is_relative_to(bundle)
    ):
        raise ValueError("Unexpected symbolic link in bundle")
    return path


def backup(directory):
    target = local(directory)
    if target.exists() or not target.parent.is_dir():
        raise ValueError("Use a new directory inside an existing private parent")
    staging = Path(tempfile.mkdtemp(prefix=".ekp-backup-", dir=target.parent))
    try:
        objects = Objects()
        with connect("OWNER") as db, maintenance(db):
            tables = fingerprints(db)
            expected = expected_objects(db)
            inventory = objects.inventory()
            if not expected.keys() <= inventory:
                raise ValueError("Referenced objects are missing")
            for key, digest in expected.items():
                data = objects.read(key)
                if sha(data) != digest:
                    raise ValueError("Source object failed checksum")
                path = object_path(staging, key)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            dump = staging / "database.dump"
            pg_tool(db, "pg_dump", "--format=custom", "--no-owner", "--no-privileges", "--file", str(dump))
            manifest = {"version": 1, "tables": tables, "objects": expected, "database": file_digest(dump),
                        "unreferenced_objects": len(inventory - expected.keys())}
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        staging.rename(target)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {"tables": len(tables), "objects": len(expected), "unreferenced_objects": manifest["unreferenced_objects"]}


def read_bundle(directory):
    bundle = local(directory)
    manifest_path, dump = bundle / "manifest.json", bundle / "database.dump"
    if manifest_path.is_symlink() or dump.is_symlink():
        raise ValueError("Unexpected symbolic link in bundle")
    manifest = json.loads(manifest_path.read_text())
    if manifest["version"] != 1 or set(manifest["tables"]) != set(TABLES):
        raise ValueError("Unexpected backup format")
    if file_digest(dump) != manifest["database"]:
        raise ValueError("Database dump checksum mismatch")
    for key, digest in manifest["objects"].items():
        if file_digest(object_path(bundle, key)) != digest:
            raise ValueError("Bundle object checksum mismatch")
    return bundle, manifest


def verify_current(db, objects, manifest):
    if fingerprints(db) != manifest["tables"]:
        raise ValueError("Database differs from the backup")
    if expected_objects(db) != manifest["objects"] or objects.inventory() != manifest["objects"].keys():
        raise ValueError("Object inventory differs from the backup")
    for key, expected in manifest["objects"].items():
        if sha(objects.read(key)) != expected:
            raise ValueError("Restored object checksum mismatch")
    return {"verified_tables": len(manifest["tables"]), "verified_objects": len(manifest["objects"]),
            "verified_rows": sum(table["count"] for table in manifest["tables"].values())}


def verify(directory):
    _, manifest = read_bundle(directory)
    with connect("OWNER") as db, maintenance(db):
        return verify_current(db, Objects(), manifest)


def restore(directory):
    bundle, manifest = read_bundle(directory)
    if os.environ.get("EKP_RESTORE_ISOLATED") != "1":
        raise ValueError("Set EKP_RESTORE_ISOLATED=1 only on a new, isolated lab instance")
    objects = Objects("WRITE")
    with connect("OWNER") as db, maintenance(db):
        # Bootstrap creates the initial schema and permissions. Refuse targets
        # that contain application data, and restore without a destructive clean.
        state = fingerprints(db)
        if any(state[name]["count"] for name in TABLES if name != "schema_migrations") or objects.inventory():
            raise ValueError("Restore requires an empty database and object bucket")
        db.rollback()
        db.execute("DROP SCHEMA public CASCADE")
        db.execute("CREATE SCHEMA public AUTHORIZATION ekp_owner")
        db.commit()
        pg_tool(db, "pg_restore", "--no-owner", "--no-privileges", "--exit-on-error", "--single-transaction",
                "--dbname", db.info.dbname, str(bundle / "database.dump"))
        permissions = ROOT / "migrations" / "002_permissions.sql"
        db.execute(permissions.read_text())
        db.commit()
        for key in manifest["objects"]:
            objects.preserve(key, object_path(bundle, key).read_bytes())
        return verify_current(db, objects, manifest)
