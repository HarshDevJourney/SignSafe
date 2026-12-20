"""A snapshot is a small fingerprint of a signed file, kept instead of the file itself.

PDF:   the text of each page (or keyed hashes of its lines), one hash of what each page
       draws, and the document properties.
Image: a 96-pixel-wide grayscale thumbnail.

Its size follows the amount of text, not the size of the file, so a 10 MB scanned
contract and a 50 KB one cost about the same: roughly 5 to 15 KB compressed.
"""
import hashlib
import hmac
import json
import zlib
from io import BytesIO

from PIL import Image
from pypdf import PdfReader

from app.services.images import image_type

VERSION = 1
THUMB_W = 96
MAX_PLAIN_CHARS = 200_000  # past this much text a document is stored as hashes, to stay small
SIGNSAFE_KEYS = ("/SignSafeSigner", "/SignSafeSignedAt", "/SignSafeSignature")


def snapshot_secret(session_secret: str) -> bytes:
    """Key for hashed lines, derived from the app secret. Rotating the secret makes old
    hashed snapshots stop matching, so changes to those would read as everything changed."""
    return hashlib.sha256(b"signsafe-snapshot:" + session_secret.encode()).digest()


# ---- shared helpers (also used by the diff engine) --------------------------
def line_key(secret: bytes, line: str) -> str:
    """Keyed hash of one line. Without the secret it cannot be reversed or guessed offline."""
    return hmac.new(secret, line.encode(), hashlib.sha256).hexdigest()[:16]


def page_lines(page) -> list[str]:
    try:
        text = page.extract_text() or ""
    except Exception:
        text = ""
    return [ln.rstrip() for ln in text.splitlines() if ln.strip()]


def page_fingerprint(page) -> str:
    """Short hash of what a page draws (content stream and images). Catches non-text edits."""
    h = hashlib.sha256()
    try:
        contents = page.get_contents()
        h.update(contents.get_data() if contents is not None else b"")
    except Exception:
        pass
    try:
        for img in page.images:
            h.update(hashlib.sha256(img.data).digest())
    except Exception:
        pass
    return h.hexdigest()[:16]


def pdf_meta(reader: PdfReader) -> dict[str, list]:
    """{key: [shown value or None, short hash]}. Signature fields are never shown."""
    try:
        items = {str(k): str(v) for k, v in (reader.metadata or {}).items()}
    except Exception:
        return {}
    return {
        k: [None if k in SIGNSAFE_KEYS else v[:80], hashlib.sha256(v.encode()).hexdigest()[:12]]
        for k, v in items.items()
    }


def thumbnail(data: bytes, width: int, height: int) -> bytes:
    with Image.open(BytesIO(data)) as im:
        return im.convert("L").resize((width, height), Image.BOX).tobytes()


def thumb_height(w: int, h: int) -> int:
    return max(1, min(192, round(THUMB_W * h / max(w, 1))))


# ---- build / load -----------------------------------------------------------
def build_snapshot(signed: bytes, secret: bytes, text_mode: str = "plain") -> bytes:
    if image_type(signed):
        with Image.open(BytesIO(signed)) as im:
            w, h = im.size
        th = thumb_height(w, h)
        header = {"v": VERSION, "kind": "image", "w": w, "h": h, "tw": THUMB_W, "th": th}
        return zlib.compress(json.dumps(header).encode() + b"\x00" + thumbnail(signed, THUMB_W, th), 9)

    reader = PdfReader(BytesIO(signed))
    pages_lines = [page_lines(p) for p in reader.pages]
    chars = sum(len(ln) for lines in pages_lines for ln in lines)
    mode = "hashed" if text_mode == "hashed" or chars > MAX_PLAIN_CHARS else "plain"
    pages = [
        {"lines": [line_key(secret, ln) for ln in lines] if mode == "hashed" else lines, "fp": page_fingerprint(p)}
        for lines, p in zip(pages_lines, reader.pages)
    ]
    doc = {"v": VERSION, "kind": "pdf", "mode": mode, "pages": pages, "meta": pdf_meta(reader)}
    return zlib.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode(), 9)


def load_snapshot(blob: bytes) -> dict:
    raw = zlib.decompress(blob)
    head, _, tail = raw.partition(b"\x00")
    snap = json.loads(head)
    if snap.get("kind") == "image":
        snap["thumb"] = tail
    return snap
