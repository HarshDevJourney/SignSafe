"""A snapshot is a small fingerprint of a signed file, kept instead of the file itself.

Long PDFs (MERKLE_MIN_PAGES pages or more) and every image also carry a Merkle tree root, so a
later check can skip whole unchanged pages or tiles. Short PDFs use plain per-page hashes.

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
from app.services.merkle import MerkleTree, leaf_hash

VERSION = 2
THUMB_W = 96
TILE = 8  # image tiles are 8 x 8 thumbnail pixels
MERKLE_MIN_PAGES = 20  # default: PDFs this long (or longer) get a Merkle tree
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


def page_leaf(keys: list[str], fp: str) -> bytes:
    """Merkle leaf for one page: its lines (text or keyed hashes) plus what it draws."""
    return leaf_hash(("\n".join(keys) + "\x00" + fp).encode())


def tile_grid(tw: int, th: int) -> tuple[int, int]:
    return -(-tw // TILE), -(-th // TILE)  # columns, rows (ceiling division)


def tile_leaves(thumb: bytes, tw: int, th: int) -> list[bytes]:
    """One Merkle leaf per 8x8 tile of the thumbnail, left to right, top to bottom.
    Brightness is rounded to 16 levels first so tiny encoding noise rarely changes a leaf."""
    cols, rows = tile_grid(tw, th)
    leaves = []
    for ty in range(rows):
        for tx in range(cols):
            cells = bytearray()
            for y in range(ty * TILE, min(th, (ty + 1) * TILE)):
                row = thumb[y * tw + tx * TILE : y * tw + min(tw, (tx + 1) * TILE)]
                cells.extend(b >> 4 for b in row)
            leaves.append(leaf_hash(bytes(cells)))
    return leaves


def thumbnail(data: bytes, width: int, height: int) -> bytes:
    with Image.open(BytesIO(data)) as im:
        return im.convert("L").resize((width, height), Image.BOX).tobytes()


def thumb_height(w: int, h: int) -> int:
    return max(1, min(192, round(THUMB_W * h / max(w, 1))))


# ---- build / load -----------------------------------------------------------
def build_snapshot(
    signed: bytes, secret: bytes, text_mode: str = "plain", merkle_min_pages: int = MERKLE_MIN_PAGES
) -> bytes:
    if image_type(signed):
        with Image.open(BytesIO(signed)) as im:
            w, h = im.size
        th = thumb_height(w, h)
        thumb = thumbnail(signed, THUMB_W, th)
        root = MerkleTree(tile_leaves(thumb, THUMB_W, th)).root.hex()
        header = {"v": VERSION, "kind": "image", "w": w, "h": h, "tw": THUMB_W, "th": th, "root": root}
        return zlib.compress(json.dumps(header).encode() + b"\x00" + thumb, 9)

    reader = PdfReader(BytesIO(signed))
    pages_lines = [page_lines(p) for p in reader.pages]
    chars = sum(len(ln) for lines in pages_lines for ln in lines)
    mode = "hashed" if text_mode == "hashed" or chars > MAX_PLAIN_CHARS else "plain"
    pages = [
        {"lines": [line_key(secret, ln) for ln in lines] if mode == "hashed" else lines, "fp": page_fingerprint(p)}
        for lines, p in zip(pages_lines, reader.pages)
    ]
    doc = {"v": VERSION, "kind": "pdf", "mode": mode, "pages": pages, "meta": pdf_meta(reader)}
    if len(pages) >= merkle_min_pages:  # long document: add the Merkle root (the tree itself is rebuilt on demand)
        leaves = [page_leaf(p["lines"], p["fp"]) for p in pages]
        doc["tree"], doc["root"] = True, MerkleTree(leaves).root.hex()
    return zlib.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode(), 9)


def load_snapshot(blob: bytes) -> dict:
    raw = zlib.decompress(blob)
    head, _, tail = raw.partition(b"\x00")
    snap = json.loads(head)
    if snap.get("kind") == "image":
        snap["thumb"] = tail
    return snap


def snapshot_root(blob: bytes) -> str | None:
    """The Merkle root of a snapshot, or None for short PDFs that use plain hashes."""
    return load_snapshot(blob).get("root")
