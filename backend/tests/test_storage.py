"""The storage plan: keep a small snapshot, not the document."""
from datetime import timedelta
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select

from app.config import get_settings
from app.models import Document, Signature, utcnow
from app.services.maintenance import run_maintenance
from app.services.snapshot import build_snapshot, load_snapshot, snapshot_secret
from tests.test_diff import LINES, edit_signed_pdf, make_pdf, sign_pdf, verify


@pytest.fixture()
def settings_env(monkeypatch):
    def apply(**env):
        for key, value in env.items():
            monkeypatch.setenv(key, str(value))
        get_settings.cache_clear()

    yield apply
    monkeypatch.undo()
    get_settings.cache_clear()


def load_doc(session_factory, document_id) -> Document:
    with session_factory() as db:
        return db.get(Document, document_id)


def test_original_is_deleted_when_signed(flow, session_factory):
    signed = sign_pdf(flow, LINES)
    doc = load_doc(session_factory, flow.document_id)
    assert doc.file_data is None  # the upload is gone
    assert doc.snapshot and len(doc.snapshot) < 25_000  # only the small snapshot stays
    assert doc.signed_data == signed and doc.signed_data_expires_at is not None
    assert doc.signed_hash and doc.original_hash


def test_pending_document_still_keeps_its_upload(flow, session_factory):
    flow.upload()
    assert load_doc(session_factory, flow.document_id).file_data is not None


def test_changes_are_still_shown_after_the_signed_copy_expires(flow, client, session_factory):
    signed = sign_pdf(flow, LINES)
    with session_factory() as db:
        doc = db.get(Document, flow.document_id)
        doc.signed_data_expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
        run_maintenance(db, get_settings())
    assert load_doc(session_factory, flow.document_id).signed_data is None  # nothing heavy left

    res = client.get(f"/api/documents/{flow.document_id}/download")
    assert res.status_code == 410 and res.json()["error"] == "signed_copy_expired"

    assert verify(client, "a.pdf", signed)["valid"] is True  # same hash still verifies
    forged = edit_signed_pdf(signed, ["Service agreement", "Total fee: $40,000"] + LINES[2:])
    body = verify(client, "a.pdf", forged)
    assert body["valid"] is False and body["diff"]["additions"] == 1 and body["diff"]["deletions"] == 1
    audit = client.get(f"/api/documents/{flow.document_id}/audit").json()
    assert audit["download_available"] is False


def test_zero_days_keeps_no_signed_copy(flow, client, session_factory, settings_env):
    settings_env(SIGNED_COPY_DAYS=0)
    sign_pdf_bytes = make_pdf(LINES)
    flow.pdf = sign_pdf_bytes
    flow.sign_fully()
    doc = load_doc(session_factory, flow.document_id)
    assert doc.file_data is None and doc.signed_data is None and doc.snapshot
    assert client.get(f"/api/documents/{flow.document_id}/download").status_code == 410


def test_hashed_mode_stores_no_text_and_hides_removed_lines(flow, client, session_factory, settings_env):
    settings_env(SNAPSHOT_TEXT="hashed")
    signed = sign_pdf(flow, LINES)
    snap = load_snapshot(load_doc(session_factory, flow.document_id).snapshot)
    assert snap["mode"] == "hashed"
    assert all("Total fee" not in ln for page in snap["pages"] for ln in page["lines"])  # no text kept

    forged = edit_signed_pdf(signed, ["Service agreement", "Total fee: $40,000"] + LINES[2:])
    diff = verify(client, "a.pdf", forged)["diff"]
    rows = diff["pages"][0]["rows"]
    removed = [r["text"] for r in rows if r["op"] == "del"]
    added = [r["text"] for r in rows if r["op"] == "add"]
    assert removed == ["Removed line (text not stored)"] and added == ["Total fee: $40,000"]
    assert any("not stored" in n or "no copy" in n for n in diff["notes"])


def test_documents_signed_before_snapshots_are_upgraded(flow, client, session_factory):
    signed = sign_pdf(flow, LINES)
    with session_factory() as db:  # make it look like an old row: full upload, full signed copy, no snapshot
        doc = db.get(Document, flow.document_id)
        doc.snapshot, doc.file_data, doc.signed_data_expires_at, doc.kind = None, make_pdf(LINES), None, "pdf"
        db.commit()
        result = run_maintenance(db, get_settings())
    assert result["upgraded"] == 1
    doc = load_doc(session_factory, flow.document_id)
    assert doc.snapshot and doc.file_data is None and doc.signed_data_expires_at is not None
    forged = edit_signed_pdf(signed, LINES[:-1])
    assert verify(client, "a.pdf", forged)["diff"]["deletions"] == 1


def test_snapshot_size_follows_the_text_not_the_file_size():
    secret = snapshot_secret("x")
    big_scan = Image.effect_noise((3000, 2000), 40).convert("RGB")
    buf = BytesIO()
    big_scan.save(buf, "PNG")
    small = Image.effect_noise((300, 200), 40).convert("RGB")
    buf2 = BytesIO()
    small.save(buf2, "PNG")
    assert len(buf.getvalue()) > 100 * len(buf2.getvalue()) // 3  # files differ by far more than 10x
    a, b = build_snapshot(buf.getvalue(), secret), build_snapshot(buf2.getvalue(), secret)
    assert len(a) < 12_000 and len(b) < 12_000  # but snapshots are both tiny and similar


def test_same_signature_on_a_pdf_and_an_image_still_finds_the_right_document(
    client, sender, pdf_bytes, signature_data_url
):
    from tests.conftest import Flow

    buf = BytesIO()
    Image.effect_noise((400, 300), 30).convert("RGB").save(buf, "PNG")
    image_flow, pdf_flow = (Flow(client, sender, pdf_bytes, signature_data_url) for _ in range(2))
    image_flow.upload(filename="photo.png", data=buf.getvalue(), content_type="image/png")
    image_flow.request_otp()
    assert image_flow.submit(image_flow.verify_otp().json()["session_token"]).status_code == 200
    signed = sign_pdf(pdf_flow, LINES)  # same signature image as the photo above

    forged = edit_signed_pdf(signed, LINES[:-1])
    body = verify(client, "a.pdf", forged)
    assert body["document_id"] == pdf_flow.document_id
    assert body["diff"]["kind"] == "text" and body["diff"]["deletions"] == 1
