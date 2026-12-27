"""A PDF and its own checksum are not evidence of which decision it belongs to."""

import hashlib
import sqlite3
from contextlib import closing

from opspilot_x.copilot import receipts

from copilot_fixtures import copilot_client, effect_rows
from test_copilot_receipts import apply_receipt, retry_report
from test_copilot_worker import EXECUTIONS, Clock, execution


def test_a_different_valid_pdf_with_matching_checksum_is_not_served_or_cached(tmp_path):
    path = tmp_path / "binding.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id, receipt_id = apply_receipt(client, path, clock)
        uri = f"{EXECUTIONS}/{execution_id}/receipts/{receipt_id}"
        payload = client.get(uri).json()
        original = retry_report(client, path, clock, execution_id, receipt_id)
        replacement = receipts.render_copilot_receipt({**payload, "receiptId": "unrelated"})
        checksum = hashlib.sha256(replacement).hexdigest()
        assert original.content != replacement
        before = effect_rows(path)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE receipt_reports_v2 SET pdf_bytes=?,pdf_digest=? WHERE receipt_id=?",
                (replacement, checksum, receipt_id),
            )
        response = client.get(uri + "/pdf", headers={"If-None-Match": f'"{checksum}"'})
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "RECEIPT_UNVERIFIED"
        assert "etag" not in response.headers
        assert execution(client, execution_id)["receipts"][0]["reportStatus"] == "FAILED"
        assert client.get(uri).json() == payload
        assert effect_rows(path) == before


def test_older_unbound_pdf_needs_an_exact_match_with_the_verified_public_record(tmp_path):
    path = tmp_path / "legacy-report.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id, receipt_id = apply_receipt(client, path, clock)
        uri = f"{EXECUTIONS}/{execution_id}/receipts/{receipt_id}"
        original = retry_report(client, path, clock, execution_id, receipt_id)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE receipt_reports_v2 SET binding_digest=NULL")
        assert client.get(uri + "/pdf").content == original.content
        with closing(sqlite3.connect(path)) as db, db:
            different = receipts.render_copilot_receipt(
                {**client.get(uri).json(), "actorRef": "other"}
            )
            db.execute(
                "UPDATE receipt_reports_v2 SET pdf_bytes=?,pdf_digest=?",
                (different, hashlib.sha256(different).hexdigest()),
            )
        assert client.get(uri + "/pdf").status_code == 409


def test_malformed_cited_document_withholds_downloads_before_cache_validation(tmp_path):
    path = tmp_path / "bad-evidence.sqlite3"
    clock = Clock()
    with copilot_client(path, phase=3, clock=clock) as client:
        execution_id, receipt_id = apply_receipt(client, path, clock)
        uri = f"{EXECUTIONS}/{execution_id}/receipts/{receipt_id}"
        evidence_id = client.get(uri).json()["evidenceRefs"][0]["evidenceId"]
        original = retry_report(client, path, clock, execution_id, receipt_id)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE evidence_documents SET payload='invalid' WHERE evidence_id=?",
                (evidence_id,),
            )
        for suffix in ("", "/pdf"):
            denied = client.get(uri + suffix, headers={"If-None-Match": original.headers["etag"]})
            assert denied.status_code == 404
            assert "etag" not in denied.headers and evidence_id not in denied.text
