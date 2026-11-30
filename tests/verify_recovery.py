"""Run after the isolated restore has matched the backup, before discarding that lab."""

from ekp.db import connect, sha
from ekp.ingestion import resolve
from ekp.objects import Objects
from ekp.queries import Knowledge


def main():
    objects = Objects()
    with connect() as db:
        auditor = Knowledge(db, "auditor")
        coast = Knowledge(db, "coast")
        assert auditor.orders(id="wo-001")[0]["status"] == "closed"
        assert not coast.orders(id="wo-003")
        results = auditor.documents(q="strainer", order="wo-001", format="pdf")
        assert len(results) == 1
        restored = results[0]
        assert sha(auditor.original(restored["version_id"], objects)[0]) == restored["sha256"]
        assert auditor.sources(restored["version_id"])[0]["revision"] == 2
        assert not any(row["external_id"] == "missing-001" for row in auditor.review())
        assert any(doc["document_id"] == "exception-missing" for doc in auditor.documents(order="wo-001"))
        rows = {row["external_id"]: row for row in auditor.review()}
        assert rows["ambiguous-001"]["candidates"] == ["wo-001", "wo-003"]
        assert rows["invalid-001"]["state"] == "quarantined"
        assert rows["conflict-001"]["state"] == "review"
    with connect("WRITE") as db:
        writer = Objects("WRITE")
        resolved = resolve(db, writer, rows["ambiguous-001"]["id"], "wo-001")
        dismissed = resolve(db, writer, rows["conflict-001"]["id"])
        assert resolved["state"] == "published" and dismissed["state"] == "dismissed"
    with connect() as db:
        auditor = Knowledge(db, "auditor")
        assert any(doc["document_id"] == "exception-ambiguous"
                   for doc in auditor.documents(q="transfer pump handover", order="wo-001"))
        assert {"review_dismissed", "review_linked"} <= {event["event"] for event in auditor.events()}
    print("Restored search, integrity, branch scope, upstream correction and audited manual review passed.")


if __name__ == "__main__":
    main()
