import re
from io import BytesIO

from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

LINES = ["Service agreement", "Total fee: $4,000", "Payment due within 30 days", "Pay into account 2214"]


def make_pdf(lines):
    buf = BytesIO()
    c = canvas.Canvas(buf)
    for i, line in enumerate(lines):
        c.drawString(72, 760 - i * 24, line)
    c.save()
    return buf.getvalue()


def edit_signed_pdf(signed: bytes, new_lines) -> bytes:
    """What a forger does: swap the first page's content but keep the rest of the file."""
    signed_reader = PdfReader(BytesIO(signed))
    forged_page = PdfReader(BytesIO(make_pdf(new_lines))).pages[0]
    writer = PdfWriter()
    writer.add_page(forged_page)
    for page in signed_reader.pages[1:]:
        writer.add_page(page)
    writer.add_metadata({k: str(v) for k, v in signed_reader.metadata.items()})
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def sign_pdf(flow, lines):
    flow.pdf = make_pdf(lines)
    flow.sign_fully()
    return flow.client.get(f"/api/documents/{flow.document_id}/download").content


def verify(client, name, data, mime="application/pdf"):
    return client.post("/api/verify", files={"file": (name, data, mime)}).json()


def test_valid_file_has_no_diff(flow, client):
    signed = sign_pdf(flow, LINES)
    assert verify(client, "a.pdf", signed)["diff"] is None


def test_edited_pdf_shows_added_and_removed_lines_with_changed_words(flow, client):
    signed = sign_pdf(flow, LINES)
    forged = edit_signed_pdf(
        signed, ["Service agreement", "Total fee: $40,000", "Payment due within 3 days", "Pay into account 9087"]
    )
    body = verify(client, "a.pdf", forged)
    assert body["valid"] is False and body["file_hash_matches"] is False
    assert body["document_id"] == flow.document_id and body["filename"] == "contract.pdf"

    diff = body["diff"]
    assert diff["kind"] == "text"
    assert (diff["additions"], diff["deletions"]) == (3, 3)
    page = diff["pages"][0]
    assert page["status"] == "changed"
    removed = [r["text"] for r in page["rows"] if r["op"] == "del"]
    added = [r["text"] for r in page["rows"] if r["op"] == "add"]
    assert removed == LINES[1:] and added[0] == "Total fee: $40,000"
    # the unchanged heading stays as context
    assert any(r["op"] == "context" and r["text"] == "Service agreement" for r in page["rows"])
    # only the words that differ are marked
    fee_add = next(r for r in page["rows"] if r["op"] == "add" and r["text"].startswith("Total fee"))
    assert [p["text"] for p in fee_add["parts"] if p["changed"]] == ["40"]
    # the QR page is untouched and labelled
    assert diff["pages"][-1]["status"] == "unchanged"
    assert diff["pages"][-1]["label"] == "Verification page (QR code)"


def test_tamper_is_written_to_the_audit_trail(flow, client):
    signed = sign_pdf(flow, LINES)
    verify(client, "a.pdf", edit_signed_pdf(signed, LINES[:-1]))
    audit = client.get(f"/api/documents/{flow.document_id}/audit").json()
    assert audit["events"][-1]["event_type"] == "tamper_detected"
    assert audit["chain_intact"] is True


def test_removed_page_is_reported(flow, client):
    signed = sign_pdf(flow, LINES)
    reader = PdfReader(BytesIO(signed))
    writer = PdfWriter(clone_from=reader)
    writer.remove_page(len(reader.pages) - 1)  # drop the QR page
    out = BytesIO()
    writer.write(out)
    diff = verify(client, "a.pdf", out.getvalue())["diff"]
    assert [p["status"] for p in diff["pages"]] == ["unchanged", "removed"]
    assert diff["pages"][1]["label"] == "Verification page (QR code)"


def test_pdf_without_the_hidden_signature_cannot_be_matched(flow, client):
    signed = sign_pdf(flow, LINES)
    writer = PdfWriter(clone_from=PdfReader(BytesIO(signed)))
    writer.metadata = None
    writer.remove_page(len(writer.pages) - 1)
    out = BytesIO()
    writer.write(out)
    body = verify(client, "a.pdf", out.getvalue())
    assert body["valid"] is False and body["diff"] is None and body["document_id"] is None


def test_unrelated_pdf_gets_no_diff(flow, client):
    sign_pdf(flow, LINES)
    body = verify(client, "other.pdf", make_pdf(["Something else"]))
    assert body["valid"] is False and body["diff"] is None


def test_edited_image_returns_changed_regions(flow, client):
    base = Image.effect_noise((800, 600), 20).convert("RGB")
    buf = BytesIO()
    base.save(buf, "PNG")
    flow.upload(filename="photo.png", data=buf.getvalue(), content_type="image/png")
    flow.request_otp()
    assert flow.submit(flow.verify_otp().json()["session_token"]).status_code == 200
    signed = client.get(f"/api/documents/{flow.document_id}/download").content

    # Forge: paint a white box in the lower right, keep the hidden metadata chunk.
    edited = Image.open(BytesIO(signed)).convert("RGB")
    ImageDraw.Draw(edited).rectangle((560, 400, 760, 520), fill=(255, 255, 255))
    out = BytesIO()
    edited.save(out, "PNG")
    forged = out.getvalue()
    # re-attach the signature chunk the way a metadata-preserving editor would
    from app.services.images import embed_hidden

    payload = re.search(rb"SignSafe\0(\{.*?\})", signed).group(1)
    forged = embed_hidden(forged, payload)

    body = verify(client, "photo.png", forged, "image/png")
    assert body["valid"] is False and body["document_id"] == flow.document_id
    diff = body["diff"]
    assert diff["kind"] == "image"
    regions = diff["image"]["regions"]
    assert len(regions) == 1
    r = regions[0]
    assert r["x"] <= 560 / 800 + 0.01 and r["x"] + r["w"] >= 760 / 800
    assert r["y"] <= 400 / 600 + 0.01 and r["y"] + r["h"] >= 520 / 600
    assert 3 < diff["image"]["changed_percent"] < 8


def test_stripped_metadata_is_still_matched_through_the_qr_page(flow, client):
    signed = sign_pdf(flow, LINES)
    writer = PdfWriter(clone_from=PdfReader(BytesIO(signed)))
    writer.metadata = None
    out = BytesIO()
    writer.write(out)
    body = verify(client, "a.pdf", out.getvalue())
    assert body["document_id"] == flow.document_id
    assert any("SignSafeSignature" in n and "removed" in n for n in body["diff"]["notes"]) or body["diff"]["notes"]
