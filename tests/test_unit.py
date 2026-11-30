import asyncio
import json
from pathlib import Path

import httpx
import pytest

from ekp.db import original_key, sha
from ekp.extraction import Rejected, extract
from ekp.ingestion import SourceUnavailable, fetch
from ekp.objects import MAX_FILE
from ekp.sources import create_source_app, dataset, make_pdf


def test_dataset_is_reproducible_and_updates_are_bounded():
    assert dataset() == dataset()
    baseline, files = dataset()
    updated, changed = dataset("updated")
    assert len(baseline["erp"]) == 61
    assert files["archive", "att-001"] == files["mailbox", "copy-001"]
    assert files["archive", "att-001"] != changed["archive", "att-001"]
    assert baseline["erp"] == updated["erp"]
    assert all(kind in baseline for kind in ("archive", "mailbox", "field"))


@pytest.mark.parametrize("name, data, expected", [
    ("report.pdf", make_pdf(["Synthetic pump report", "(signed)"]), "Synthetic pump report\n(signed)"),
    ("reading.csv", b"reading,value\r\npressure,45\r\n", "reading | value\npressure | 45"),
    ("memo.txt", "  Synthetic memo\n Second line  ".encode(), "Synthetic memo\nSecond line"),
])
def test_supported_formats(name, data, expected):
    assert extract(name, data) == (name.split(".")[1], expected)


@pytest.mark.parametrize("name, data, code", [
    ("report.pdf", b"%PDF-1.4\nIncomplete", "invalid_file"),
    ("memo.txt", b"%PDF-1.4", "format_mismatch"),
    ("row.csv", b"a,b\n1", "invalid_csv"),
    ("memo.txt", b"\x00hidden", "invalid_control_character"),
    ("book.xlsx", b"example", "unsupported_format"),
    ("memo.txt", b"x" * (MAX_FILE + 1), "invalid_file_size"),
])
def test_quarantine_reasons(name, data, code):
    with pytest.raises(Rejected, match=code):
        extract(name, data)


def test_original_keys_accept_only_digests():
    digest = sha(b"fixture")
    assert original_key(digest) == "originals/" + digest[:2] + "/" + digest
    with pytest.raises(ValueError, match="Invalid SHA-256"):
        original_key("unrecognized/object-key")


def test_source_rest_contract_and_transient_fault():
    async def verify():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_source_app()),
                                     base_url="http://synthetic.invalid") as client:
            manifest = await client.get("/v1/erp/records")
            assert manifest.json()["records"][0]["external_id"] == "cu-001"
            assert (await client.get("/v1/other/records")).status_code == 422
            assert (await client.get("/v1/archive/attachments/retry-001")).status_code == 503
            recovered = await client.get("/v1/archive/attachments/retry-001", headers={"X-Lab-Attempt": "3"})
            assert recovered.status_code == 200
            assert (await client.get("/v1/archive/attachments/unknown")).status_code == 404
    asyncio.run(verify())


def test_fetch_records_retry_budget():
    with httpx.Client(base_url="http://synthetic.invalid", transport=httpx.MockTransport(
            lambda _: httpx.Response(503))) as client:
        recorded = []
        with pytest.raises(SourceUnavailable):
            fetch(client, "/v1/archive/records", MAX_FILE, lambda *event: recorded.append(event))
    assert recorded == [(1, "503"), (2, "503"), (3, "503")]


def test_evaluation_set_distinguishes_missing_and_untrusted():
    data = json.loads((Path(__file__).parent / "evaluation.json").read_text())
    assert {case["disposition"] for case in data} == {"answerable", "missing", "ambiguous", "untrusted"}
