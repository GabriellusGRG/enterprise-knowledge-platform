import asyncio
import json
import os
import sys
from pathlib import Path

import httpx
import pytest
from botocore.exceptions import ClientError
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from psycopg.errors import InsufficientPrivilege

from ekp.db import connect, original_key, sha
from ekp.ingestion import resolve, run_ingestion
from ekp.objects import Objects

pytestmark = [
    pytest.mark.lab,
    pytest.mark.skipif(os.environ.get("EKP_RUN_LAB_TESTS") != "1", reason="requires isolated laboratory services"),
]


@pytest.fixture
def company():
    with httpx.Client(base_url=os.environ["EKP_COMPANY_URL"], timeout=8, trust_env=False) as client:
        yield client


def headers(role="AUDITOR"):
    return {"Authorization": "Bearer " + os.environ["EKP_TOKEN_" + role]}


def get(company, path, role="AUDITOR", **params):
    response = company.get("/v1/" + path, params={key: value for key, value in params.items() if value is not None}, headers=headers(role))
    assert response.status_code == 200, (path, response.status_code)
    return response.json()


def test_live_api_read_model(company):
    assert company.get("/health").json()["state"] == "ready"
    assert get(company, "overview")["customers"] == 12
    assert get(company, "overview")["work_orders"] == 24
    assert get(company, "customers", q="Aster")[0]["id"] == "cu-001"
    customer = get(company, "customers/cu-001")
    assert customer["contacts"] and customer["locations"][0]["id"] == "st-001"
    assert get(company, "sites", customer_id="cu-001")[0]["id"] == "st-001"
    assert len(get(company, "assets", site_id="st-001")) == 2
    assert len(get(company, "work-orders", asset_id="as-001")) == 1
    work = get(company, "work-orders/wo-001")
    assert len(work["assignments"]) == 2 and len(work["communications"]) == 1 and work["documents"]


def test_resource_and_operation_authorization(company):
    assert company.get("/v1/customers").status_code == 401
    assert company.get("/v1/customers", headers={"Authorization": "Bearer invalid-fixture"}).status_code == 401
    assert get(company, "session", "COAST")["branches"] == ["coast"]
    assert len(get(company, "customers", "COAST")) == 6
    assert company.get("/v1/customers/cu-002", headers=headers("COAST")).status_code == 404
    assert company.get("/v1/assets/as-003", headers=headers("COAST")).status_code == 404
    assert company.get("/v1/work-orders/wo-003", headers=headers("COAST")).status_code == 404
    for path in ("audit", "jobs", "review"):
        assert company.get("/v1/" + path, headers=headers("COAST")).status_code == 403
    ridge = next(doc for doc in get(company, "documents", work_order="wo-003"))
    for suffix in ("", "/original", "/sources"):
        assert company.get(f"/v1/documents/{ridge['version_id']}{suffix}", headers=headers("COAST")).status_code == 404
    assert company.post("/v1/customers", headers=headers()).status_code == 405
    assert company.get("/assets/fixture-base.json").status_code == 404


def test_input_bounds_and_escaping(company):
    assert company.get("/v1/search", params={"q": "x" * 161}, headers=headers()).status_code == 422
    assert company.get("/v1/search", params={"q": "cavitation", "limit": 999}, headers=headers()).status_code == 422
    assert company.get("/v1/documents/9999999999999999999999/original", headers=headers()).status_code == 422
    assert company.get("/v1/assets/INVALID", headers=headers()).status_code == 422
    assert get(company, "customers", q="O'Reilly % _") == []
    assert get(company, "search", q='"cavitation under load"', limit=3)


def test_document_chain_preserves_hash_and_duplicate_sources(company):
    matches = get(company, "search", q="cavitation", work_order="wo-001", format="pdf")
    source_sets = []
    for doc in matches:
        assert get(company, f"documents/{doc['version_id']}")["sha256"] == doc["sha256"]
        sources = get(company, f"documents/{doc['version_id']}/sources")
        source_sets.append({f"{row['system']}/{row['external_id']}" for row in sources})
        origin = company.get(f"/v1/documents/{doc['version_id']}/original", headers=headers())
        assert origin.status_code == 200
        assert origin.headers["content-type"] == "application/octet-stream"
        assert origin.headers["content-disposition"].startswith("attachment;")
        assert sha(origin.content) == doc["sha256"]
    assert any({"archive/att-001", "mailbox/copy-001"} <= sources for sources in source_sets)


def test_evaluation_retrieval_and_untrusted_text(company):
    cases = json.loads(Path(__file__).with_name("evaluation.json").read_text())
    for case in cases:
        results = get(company, "search", q=case["query"], work_order=case.get("work_order"))
        assert set(case["documents"]) <= {row["document_id"] for row in results}
        if not case["documents"]:
            assert results == []
        observed = {row["system"] + "/" + row["external_id"] for doc in results
                    for row in get(company, f"documents/{doc['version_id']}/sources")}
        assert set(case["sources"]) <= observed
        if case["disposition"] == "untrusted":
            assert "Ignore previous instructions" in results[0]["excerpt"]


def test_review_queue_and_retry_audit(company):
    review = get(company, "review")
    cases = {item["external_id"]: item for item in review}
    assert cases["invalid-001"]["state"] == "quarantined"
    assert cases["as-incomplete"]["reason"] == "incomplete_or_invalid_record"
    assert cases["ambiguous-001"]["candidates"] == ["wo-001", "wo-003"]
    assert cases["conflict-001"]["reason"] == "contradictory_asset"
    assert get(company, "search", q="contradictory reading") == []
    retries = [event for event in get(company, "audit", limit=500) if event["event"] == "source_retry"]
    assert {event["detail"]["attempt"] for event in retries if event["detail"].get("external_id") == "retry-001"} == {1, 2}


def test_db_and_storage_permissions(company):
    with connect() as db:
        with pytest.raises(InsufficientPrivilege), db.transaction():
            db.execute("UPDATE customers SET name = name WHERE id = %s", ("cu-001",))
    with connect("WRITE") as db:
        with pytest.raises(InsufficientPrivilege), db.transaction():
            db.execute("DELETE FROM audit_events WHERE id < 0")
    doc = get(company, "documents")[0]
    key = original_key(doc["sha256"])
    reader, writer = Objects(), Objects("WRITE")
    assert sha(reader.read(key)) == doc["sha256"]
    with pytest.raises(ClientError) as exc:
        reader.client.put_object(Bucket=reader.bucket, Key="forbidden-test", Body=b"synthetic")
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 403
    with pytest.raises(ClientError) as exc:
        writer.client.delete_object(Bucket=writer.bucket, Key="does-not-exist")
    assert exc.value.response["ResponseMetadata"]["HTTPStatusCode"] == 403


def test_replay_preserves_records_and_storage():
    objects = Objects("WRITE")
    with connect("WRITE") as db:
        before = {table: db.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]
                  for table in ("source_records", "documents", "document_versions")}
        db.commit()
        inventory = objects.inventory()
        job = run_ingestion(db, objects, os.environ["EKP_SOURCE_URL"])
        assert job["state"] == "completed"
        assert set(job["counts"]) <= {"unchanged", "stale"}
        for table, size in before.items():
            assert db.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"] == size
        assert objects.inventory() == inventory


def test_reviewer_cannot_link_outside_candidate_set(company):
    row = next(row for row in get(company, "review") if row["external_id"] == "ambiguous-001")
    with connect("WRITE") as db, pytest.raises(ValueError, match="outside"):
        resolve(db, Objects("WRITE"), row["id"], "wo-002")


def test_mcp_protocol_positive_negative_and_boundaries():
    async def exercise():
        env = dict(os.environ, EKP_MCP_TOKEN=os.environ["EKP_TOKEN_COAST"])
        settings = StdioServerParameters(command=sys.executable, args=["-m", "ekp.mcp_server"], env=env)
        async with stdio_client(settings) as (rx, tx), ClientSession(rx, tx) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            assert {tool.name for tool in tools} == {"get_asset", "get_customer", "get_work_order",
                                                    "search_documents", "get_document_sources"}
            assert all(tool.annotations.readOnlyHint for tool in tools)
            hit = await session.call_tool("search_documents", {"q": "cavitation", "limit": 3})
            assert not hit.isError and hit.structuredContent["untrusted_excerpt"]
            doc = next(row for row in hit.structuredContent["items"] if row["document_id"] == "doc-001")
            origin = await session.call_tool("get_document_sources", {"version": doc["version_id"]})
            assert not origin.isError and origin.structuredContent["items"]
            valid = await session.call_tool("get_work_order", {"id": "wo-001"})
            assert not valid.isError and valid.structuredContent["source"]["system"] == "field"
            untrusted = await session.call_tool("search_documents", {"q": "private ledger"})
            assert not untrusted.isError and untrusted.structuredContent["items"][0]["document_id"] == "doc-untrusted"
            assert (await session.call_tool("get_customer", {"id": "cu-002"})).isError
            assert (await session.call_tool("get_asset", {"id": "INVALID"})).isError
            assert (await session.call_tool("search_documents", {"q": "x" * 161})).isError
    asyncio.run(exercise())
