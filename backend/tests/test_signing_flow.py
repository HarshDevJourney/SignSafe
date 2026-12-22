import pytest

from datetime import timedelta

from app.models import AuditEvent, SigningRequest, utcnow
from app.services.crypto import sha256_hex


def test_full_flow_produces_valid_chain_and_verifies(flow, client):
    result = flow.sign_fully()

    audit = client.get(f"/api/documents/{flow.document_id}/audit").json()
    types = [e["event_type"] for e in audit["events"]]
    assert audit["chain_intact"] is True
    assert types == ["document_uploaded", "link_opened", "otp_sent", "otp_verified", "document_signed"]

    signed = client.get(f"/api/documents/{flow.document_id}/download")
    assert signed.status_code == 200
    assert sha256_hex(signed.content) == result["final_hash"]

    check = client.post("/api/verify", files={"file": ("signed.pdf", signed.content, "application/pdf")}).json()
    assert check["valid"] is True
    assert check["file_hash_matches"] and check["seal_valid"] and check["audit_chain_intact"]


def test_flipping_one_byte_makes_verify_return_tampered(flow, client):
    flow.sign_fully()
    signed = bytearray(client.get(f"/api/documents/{flow.document_id}/download").content)
    signed[len(signed) // 2] ^= 0x01
    check = client.post("/api/verify", files={"file": ("x.pdf", bytes(signed), "application/pdf")}).json()
    assert check["valid"] is False
    assert check["file_hash_matches"] is False


def test_editing_an_audit_row_breaks_chain_at_that_event(flow, client, session_factory):
    flow.sign_fully()
    with session_factory() as db:
        victim = db.query(AuditEvent).filter_by(event_type="otp_verified").one()
        victim.payload = {"forged": True}
        victim_id = victim.id
        db.commit()
    audit = client.get(f"/api/documents/{flow.document_id}/audit").json()
    assert audit["chain_intact"] is False
    assert audit["broken_at"] == victim_id


def test_wrong_otp_three_times_locks_the_request(flow):
    flow.upload()
    flow.request_otp()
    good = flow.sender.last_code()
    wrong = "000000" if good != "000000" else "111111"
    first = flow.verify_otp(wrong)
    assert first.status_code == 400 and first.json()["attempts_left"] == 2
    assert flow.verify_otp(wrong).status_code == 400
    assert flow.verify_otp(wrong).status_code == 429
    assert flow.verify_otp(good).status_code == 429  # even the right code is refused now


def test_expired_link_is_rejected(flow, client, session_factory):
    flow.upload()
    with session_factory() as db:
        req = db.query(SigningRequest).one()
        req.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert client.get(f"/api/sign/{flow.token}").status_code == 410


def test_used_link_is_rejected(flow, client):
    flow.sign_fully()
    assert client.get(f"/api/sign/{flow.token}").status_code == 409


def test_unknown_link_is_rejected(client):
    assert client.get("/api/sign/not-a-real-token").status_code == 404


def test_submit_without_otp_session_is_rejected(flow):
    flow.upload()
    assert flow.submit("forged.token.value").status_code == 401


def test_non_pdf_is_rejected(client):
    res = client.post(
        "/api/documents",
        files={"file": ("evil.pdf", b"MZ not a pdf", "application/pdf")},
        data={"signer_email": "a@example.com", "owner_email": "b@example.com"},
    )
    assert res.status_code == 400 and res.json()["error"] == "invalid_file"


def test_oversized_file_is_rejected(client):
    big = b"%PDF-1.4\n" + b"0" * (10 * 1024 * 1024 + 10)
    res = client.post(
        "/api/documents",
        files={"file": ("big.pdf", big, "application/pdf")},
        data={"signer_email": "a@example.com", "owner_email": "b@example.com"},
    )
    assert res.status_code == 400


def test_signed_pdf_keeps_original_name_and_pages_and_adds_qr_page(flow, client, pdf_bytes):
    from io import BytesIO

    from pypdf import PdfReader

    flow.sign_fully()
    res = client.get(f"/api/documents/{flow.document_id}/download")

    # Same filename as uploaded, no "signed" anywhere in it
    disposition = res.headers["content-disposition"]
    assert 'filename="contract.pdf"' in disposition and "signed" not in disposition.lower()

    before = PdfReader(BytesIO(pdf_bytes))
    after = PdfReader(BytesIO(res.content))

    # Original pages are untouched; exactly one page (the QR page) is added at the end
    assert len(after.pages) == len(before.pages) + 1
    assert before.pages[0].extract_text() == after.pages[0].extract_text()
    assert "signer@example.com" not in after.pages[0].extract_text()
    assert f"/check/{flow.document_id}" in after.pages[-1].extract_text()

    # The signature itself stays hidden in metadata
    assert after.metadata["/SignSafeSigner"] == "signer@example.com"
    assert after.metadata["/SignSafeSignature"]


@pytest.mark.parametrize(
    "fmt,name,mime",
    [("PNG", "photo.png", "image/png"), ("JPEG", "photo.jpg", "image/jpeg"), ("WEBP", "photo.webp", "image/webp")],
)
def test_image_stays_image_with_no_qr_page(flow, client, fmt, name, mime):
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.effect_noise((800, 600), 60).convert("RGB").save(buf, fmt)
    original = buf.getvalue()
    flow.upload(filename=name, data=original, content_type=mime)
    assert client.get(f"/api/sign/{flow.token}").json()["is_image"]
    flow.request_otp()
    session = flow.verify_otp().json()["session_token"]
    assert flow.submit(session).status_code == 200

    res = client.get(f"/api/documents/{flow.document_id}/download")
    assert res.headers["content-type"] == mime
    assert f'filename="{name}"' in res.headers["content-disposition"]
    with Image.open(BytesIO(original)) as a, Image.open(BytesIO(res.content)) as b:
        assert (a.format, a.size, a.tobytes()) == (b.format, b.size, b.tobytes())

    check = client.post("/api/verify", files={"file": (name, res.content, mime)}).json()
    assert check["valid"]
    check = client.post("/api/verify", files={"file": (name, res.content + b"x", mime)}).json()
    assert not check["valid"]


def test_unsupported_image_type_is_rejected(client):
    res = client.post(
        "/api/documents",
        files={"file": ("anim.gif", b"GIF89a" + b"0" * 50, "image/gif")},
        data={"signer_email": "a@example.com", "owner_email": "b@example.com"},
    )
    assert res.status_code == 400


def test_public_check_reports_intact_record_without_leaking_email(flow, client):
    flow.sign_fully()
    res = client.get(f"/api/check/{flow.document_id}")
    body = res.json()
    assert res.status_code == 200
    assert body["signed"] and body["seal_valid"] and body["audit_chain_intact"]
    assert body["signer_hint"] == "s***@example.com"
    assert "signer@example.com" not in res.text
    # the fingerprint it returns is the one the real file has
    from app.services.crypto import sha256_hex

    assert body["final_hash"] == sha256_hex(client.get(f"/api/documents/{flow.document_id}/download").content)


def test_public_check_flags_altered_record(flow, client, session_factory):
    from app.models import AuditEvent

    flow.sign_fully()
    with session_factory() as db:
        ev = db.query(AuditEvent).filter_by(event_type="otp_sent").one()
        ev.payload = {"forged": True}
        db.commit()
    assert client.get(f"/api/check/{flow.document_id}").json()["audit_chain_intact"] is False


def test_public_check_unknown_document_is_404(client):
    assert client.get("/api/check/does-not-exist").status_code == 404
