"""Merkle tree: the tree itself, then how long PDFs and images use it."""
import json
import random
import re
import zlib
from io import BytesIO

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from sqlalchemy import select

from app.models import AuditEvent, Document
from app.services.images import embed_hidden
from app.services.merkle import MerkleTree, leaf_hash, node_hash
from tests.test_diff import verify


def leaves(n: int) -> list[bytes]:
    return [leaf_hash(f"item {i}".encode()) for i in range(n)]


# ---- the tree -------------------------------------------------------------
@pytest.mark.parametrize("n", [1, 2, 3, 5, 8, 13, 100])
def test_changed_finds_exactly_the_edited_leaves(n):
    rng = random.Random(n)
    old = leaves(n)
    edited = sorted(rng.sample(range(n), k=min(n, 3)))
    new = [leaf_hash(b"edited") if i in edited else leaf for i, leaf in enumerate(old)]
    assert MerkleTree(old).changed(MerkleTree(new)) == edited


def test_equal_trees_have_equal_roots_and_no_changes():
    a, b = MerkleTree(leaves(9)), MerkleTree(leaves(9))
    assert a.root == b.root and a.changed(b) == []


def test_any_single_edit_changes_the_root():
    base = MerkleTree(leaves(20)).root
    for i in range(20):
        items = leaves(20)
        items[i] = leaf_hash(b"x")
        assert MerkleTree(items).root != base


def test_order_matters():
    items = leaves(4)
    assert MerkleTree(items).root != MerkleTree(items[::-1]).root


@pytest.mark.parametrize("n", [1, 2, 3, 7, 16, 33])
def test_every_leaf_has_a_valid_proof(n):
    tree = MerkleTree(leaves(n))
    for i, leaf in enumerate(tree.levels[0]):
        assert MerkleTree.verify(leaf, tree.proof(i), tree.root)


def test_proof_fails_for_a_different_leaf_or_root():
    tree = MerkleTree(leaves(10))
    proof = tree.proof(4)
    assert not MerkleTree.verify(leaf_hash(b"forged"), proof, tree.root)
    assert not MerkleTree.verify(tree.levels[0][4], proof, MerkleTree(leaves(11)).root)


def test_a_node_cannot_pose_as_a_leaf():
    a, b = leaves(2)
    assert MerkleTree([a, b]).root == node_hash(a, b)
    assert MerkleTree([a, b]).root != leaf_hash(a + b)


def test_odd_leaf_is_not_duplicated():
    three = MerkleTree(leaves(3)).root
    four_with_copy = MerkleTree(leaves(3) + [leaves(3)[2]]).root
    assert three != four_with_copy


def test_comparing_different_sizes_is_refused():
    with pytest.raises(ValueError):
        MerkleTree(leaves(3)).changed(MerkleTree(leaves(4)))


def test_empty_tree_is_stable():
    assert MerkleTree([]).root == MerkleTree([]).root and len(MerkleTree([])) == 0


# ---- long PDFs ------------------------------------------------------------
def make_pages(pages: int) -> bytes:
    buf = BytesIO()
    c = canvas.Canvas(buf)
    for p in range(pages):
        for line in range(6):
            c.drawString(72, 760 - line * 24, f"Page {p + 1} clause {line + 1}: the parties agree to term {p * 6 + line}.")
        c.showPage()
    c.save()
    return buf.getvalue()


def rewrite(signed: bytes, edit) -> bytes:
    """Build a forged copy that keeps the signed file's hidden metadata."""
    reader = PdfReader(BytesIO(signed))
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        new = edit(i, page)
        if new is not None:
            writer.add_page(new)
    writer.add_metadata({k: str(v) for k, v in reader.metadata.items()})
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def sign_long(flow, pages=24):
    flow.pdf = make_pages(pages)
    flow.sign_fully()
    return flow.client.get(f"/api/documents/{flow.document_id}/download").content


def edited_page(text: str):
    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 760, text)
    c.save()
    return PdfReader(BytesIO(buf.getvalue())).pages[0]


def test_long_pdf_uses_a_merkle_tree_and_compares_only_the_changed_page(flow, client):
    signed = sign_long(flow)  # 24 pages + QR page = 25
    forged = rewrite(signed, lambda i, p: edited_page("Page 12 clause 1: the parties agree to term 999.") if i == 11 else p)
    diff = verify(client, "long.pdf", forged)["diff"]
    assert diff["method"] == "merkle"
    assert diff["merkle"]["leaf_kind"] == "pages" and diff["merkle"]["leaves"] == 25
    assert diff["merkle"]["compared"] == 1  # 24 other pages were skipped by their hashes
    assert diff["merkle"]["snapshot_intact"] is True
    changed = [p for p in diff["pages"] if p["status"] != "unchanged"]
    assert [p["new_page"] for p in changed] == [12]
    assert changed[0]["additions"] >= 1 and changed[0]["deletions"] >= 1
    assert all(p["rows"] == [] for p in diff["pages"] if p["status"] == "unchanged")  # nothing sent for untouched pages


def test_long_pdf_with_a_removed_page_still_lines_up(flow, client):
    signed = sign_long(flow)
    forged = rewrite(signed, lambda i, p: None if i == 4 else p)
    diff = verify(client, "long.pdf", forged)["diff"]
    assert diff["method"] == "merkle"
    statuses = [p["status"] for p in diff["pages"]]
    assert statuses.count("removed") == 1 and statuses.count("changed") == 0
    removed = next(p for p in diff["pages"] if p["status"] == "removed")
    assert removed["old_page"] == 5
    assert diff["merkle"]["compared"] == 1


def test_short_pdf_keeps_simple_hashes(flow, client):
    from tests.test_diff import LINES, edit_signed_pdf, sign_pdf

    signed = sign_pdf(flow, LINES)
    diff = verify(client, "a.pdf", edit_signed_pdf(signed, LINES[:-1]))["diff"]
    assert diff["method"] == "simple" and diff["merkle"] is None


def test_the_snapshot_hash_and_root_are_written_to_the_audit_chain(flow, session_factory):
    sign_long(flow)
    with session_factory() as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.document_id == flow.document_id)).all()
        signed = next(e for e in events if e.event_type == "document_signed")
        doc = db.get(Document, flow.document_id)
        assert re.fullmatch(r"[0-9a-f]{64}", signed.payload["snapshot_hash"])
        assert re.fullmatch(r"[0-9a-f]{64}", signed.payload["snapshot_root"])
        assert json.loads(zlib.decompress(doc.snapshot))["root"] == signed.payload["snapshot_root"]


def test_an_edited_snapshot_is_detected(flow, client, session_factory):
    signed = sign_long(flow)
    with session_factory() as db:  # someone with database access rewrites the stored text
        doc = db.get(Document, flow.document_id)
        snap = json.loads(zlib.decompress(doc.snapshot))
        snap["pages"][3]["lines"][0] = "Page 4 clause 1: nothing to see here."
        doc.snapshot = zlib.compress(json.dumps(snap).encode())
        db.commit()
    forged = rewrite(signed, lambda i, p: edited_page("Page 12 changed.") if i == 11 else p)
    diff = verify(client, "long.pdf", forged)["diff"]
    assert any("integrity" in n for n in diff["notes"])
    assert diff["merkle"]["snapshot_intact"] is False


def test_a_snapshot_edit_that_also_breaks_the_root_is_caught_without_the_audit_hash(flow, client, session_factory):
    """The Merkle root stored inside the snapshot catches an edit even for a document with no audit hash."""
    signed = sign_long(flow)
    with session_factory() as db:
        doc = db.get(Document, flow.document_id)
        snap = json.loads(zlib.decompress(doc.snapshot))
        snap["pages"][0]["lines"][0] = "tampered"
        doc.snapshot = zlib.compress(json.dumps(snap).encode())
        events = db.scalars(select(AuditEvent).where(AuditEvent.document_id == flow.document_id)).all()
        for e in events:  # pretend this document was signed before audit hashes existed
            if e.event_type == "document_signed":
                e.payload = {k: v for k, v in e.payload.items() if not k.startswith("snapshot")}
        db.commit()
    forged = rewrite(signed, lambda i, p: edited_page("Page 12 changed.") if i == 11 else p)
    assert any("integrity" in n for n in verify(client, "long.pdf", forged)["diff"]["notes"])


# ---- images ---------------------------------------------------------------
def test_image_uses_a_tile_grid_and_only_the_changed_tiles_differ(flow, client):
    flow.upload(filename="photo.png", data=_png(Image.effect_noise((800, 600), 20).convert("RGB")), content_type="image/png")
    flow.request_otp()
    assert flow.submit(flow.verify_otp().json()["session_token"]).status_code == 200
    signed = client.get(f"/api/documents/{flow.document_id}/download").content

    edited = Image.open(BytesIO(signed)).convert("RGB")
    ImageDraw.Draw(edited).rectangle((560, 400, 760, 520), fill=(255, 255, 255))
    payload = re.search(rb"SignSafe\0(\{.*?\})", signed).group(1)
    forged = embed_hidden(_png(edited), payload)

    diff = verify(client, "photo.png", forged, "image/png")["diff"]
    info = diff["merkle"]
    assert diff["method"] == "merkle" and info["leaf_kind"] == "tiles"
    assert 0 < info["compared"] < info["leaves"] // 2  # only the touched tiles were examined
    assert len(diff["image"]["regions"]) == 1 and info["snapshot_intact"] is True


def test_resaving_an_image_without_edits_reports_no_visible_change(flow, client):
    base = Image.effect_noise((800, 600), 20).convert("RGB")
    flow.upload(filename="photo.png", data=_png(base), content_type="image/png")
    flow.request_otp()
    assert flow.submit(flow.verify_otp().json()["session_token"]).status_code == 200
    signed = client.get(f"/api/documents/{flow.document_id}/download").content
    payload = re.search(rb"SignSafe\0(\{.*?\})", signed).group(1)
    buf = BytesIO()
    Image.open(BytesIO(signed)).convert("RGB").save(buf, "JPEG", quality=92)  # lossy re-encode, same picture
    # the file type changes, so keep the hidden data in a JPEG comment the same way the app does
    from app.services.images import embed_hidden as embed

    diff = verify(client, "photo.jpg", embed(buf.getvalue(), payload), "image/jpeg")["diff"]
    assert diff["image"]["regions"] == []


def _png(image: Image.Image) -> bytes:
    buf = BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()
