"""Explain WHAT changed between a signed file (kept only as a snapshot) and the file in hand.

PDFs are compared like git compares code: page by page, line by line, with the changed
words marked inside an edited line. If the snapshot holds text, removed lines are shown;
if it holds keyed hashes only, removed lines are counted but their text stays unknown.
Images are compared on a small grayscale grid and the changed areas come back as boxes.
"""
import difflib
import re
from io import BytesIO

from PIL import Image
from pypdf import PdfReader

from app.schemas import DiffPart, DiffReport, DiffRow, ImageDiff, ImageRegion, MerkleInfo, PageDiff
from app.services.images import image_type
from app.services.merkle import MerkleTree
from app.services.snapshot import (
    SIGNSAFE_KEYS,
    TILE,
    line_key,
    page_fingerprint,
    page_lines,
    page_leaf,
    pdf_meta,
    thumbnail,
    tile_grid,
    tile_leaves,
)

MAX_ROWS = 6000  # keeps the response (and the page) small for very long documents
WORD = re.compile(r"\s+|\w+|[^\w\s]", re.UNICODE)
REMOVED_UNKNOWN = "Removed line (text not stored)"
BROKEN_SNAPSHOT = "The stored summary of this document failed its own integrity check, so these results may be unreliable."
PIXEL_THRESHOLD = 24  # gray levels (of 255) a grid cell must move to count as changed


# ---- public entry ---------------------------------------------------------
def build_diff(snapshot: dict, changed: bytes, secret: bytes) -> DiffReport:
    try:
        if snapshot.get("kind") == "image" and image_type(changed):
            return _image_report(snapshot, changed)
        if snapshot.get("kind") == "pdf" and changed.startswith(b"%PDF-"):
            return _pdf_report(snapshot, changed, secret)
    except Exception:
        pass
    return DiffReport(
        kind="binary",
        notes=[
            "This file is not the same kind of file as the one that was signed, or it could not be read.",
            "Lines and areas cannot be compared.",
        ],
    )


def change_score(report: DiffReport) -> int:
    """How big the change is. Used to pick the best original when two could match.
    A report that could not compare at all (wrong kind of file) never beats a real one."""
    if report.kind == "binary":
        return 10**9
    score = report.additions + report.deletions + len(report.notes)
    if report.image:
        score += int(report.image.changed_percent * 100) + len(report.image.regions)
    return score


# ---- PDF ------------------------------------------------------------------
def _split_words(old: str, new: str) -> tuple[list[DiffPart], list[DiffPart]]:
    a, b = WORD.findall(old), WORD.findall(new)
    left: list[DiffPart] = []
    right: list[DiffPart] = []

    def push(target: list[DiffPart], text: str, changed: bool) -> None:
        if not text:
            return
        if target and target[-1].changed == changed:
            target[-1].text += text
        else:
            target.append(DiffPart(text=text, changed=changed))

    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        same = tag == "equal"
        push(left, "".join(a[i1:i2]), not same)
        push(right, "".join(b[j1:j2]), not same)
    return left, right


def _line_rows(old_keys: list[str], old_text: list[str] | None, new_keys: list[str], new_text: list[str]) -> list[DiffRow]:
    """old_text is None when the snapshot kept hashes only."""
    rows: list[DiffRow] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old_keys, b=new_keys, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                rows.append(DiffRow(op="context", old_no=i1 + k + 1, new_no=j1 + k + 1, text=new_text[j1 + k]))
            continue
        dels = [
            DiffRow(op="del", old_no=i + 1, text=old_text[i] if old_text is not None else REMOVED_UNKNOWN)
            for i in range(i1, i2)
        ]
        adds = [DiffRow(op="add", new_no=j + 1, text=new_text[j]) for j in range(j1, j2)]
        if old_text is not None:  # a line that was edited (not replaced outright) gets its words marked
            for d, a in zip(dels, adds):
                if difflib.SequenceMatcher(a=d.text, b=a.text, autojunk=False).ratio() >= 0.5:
                    d.parts, a.parts = _split_words(d.text, a.text)
        rows.extend(dels)
        rows.extend(adds)
    return rows


def _align_pages(old: list[str], new: list[str]) -> list[tuple[int | None, int | None]]:
    pairs: list[tuple[int | None, int | None]] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        n = min(i2 - i1, j2 - j1) if tag in ("equal", "replace") else 0
        pairs += [(i1 + k, j1 + k) for k in range(n)]
        pairs += [(i, None) for i in range(i1 + n, i2)]
        pairs += [(None, j) for j in range(j1 + n, j2)]
    return pairs


def _metadata_notes(old: dict[str, list], new: dict[str, list]) -> list[str]:
    notes = []
    for key in sorted(set(old) | set(new)):
        before, after = old.get(key), new.get(key)
        if before and after and before[1] == after[1]:
            continue
        name = key.lstrip("/")
        if key in SIGNSAFE_KEYS:  # never print the signature image or signer details
            what = "removed" if after is None else "added" if before is None else "changed"
            notes.append(f"The hidden signature field {name} was {what}.")
        elif before is None:
            notes.append(f"Document property {name} was added: {after[0]}")
        elif after is None:
            notes.append(f"Document property {name} was removed (was: {before[0]}).")
        else:
            notes.append(f"Document property {name} changed from {before[0]} to {after[0]}.")
    return notes


def _pdf_report(snap: dict, changed: bytes, secret: bytes) -> DiffReport:
    reader = PdfReader(BytesIO(changed))
    new_pages = list(reader.pages)
    new_text = [page_lines(p) for p in new_pages]
    hashed = snap["mode"] == "hashed"
    new_keys = [[line_key(secret, ln) for ln in lines] for lines in new_text] if hashed else new_text
    old_pages = snap["pages"]
    old_keys = [p["lines"] for p in old_pages]
    new_fps = [page_fingerprint(p) for p in new_pages]

    # Long documents carry a Merkle tree: one hash per page, joined up to a single root.
    tree_mode = bool(snap.get("tree"))
    intact = True
    same_page = None  # tells us a page is untouched without reading its lines
    if tree_mode:
        old_leaves = [page_leaf(p["lines"], p["fp"]) for p in old_pages]
        new_leaves = [page_leaf(k, fp) for k, fp in zip(new_keys, new_fps)]
        old_tree, new_tree = MerkleTree(old_leaves), MerkleTree(new_leaves)
        intact = old_tree.root.hex() == snap.get("root")
        if len(old_leaves) == len(new_leaves):  # same page count: walk down the tree to the changed pages
            differing = set(old_tree.changed(new_tree))
            pairs = [(i, i) for i in range(len(old_leaves))]
            same_page = lambda oi, ni: oi not in differing  # noqa: E731
        else:  # pages were added or removed: line pages up by their hashes
            pairs = _align_pages([h.hex() for h in old_leaves], [h.hex() for h in new_leaves])
            same_page = lambda oi, ni: old_leaves[oi] == new_leaves[ni]  # noqa: E731
    else:
        pairs = _align_pages(["\n".join(k) for k in old_keys], ["\n".join(k) for k in new_keys])

    pages: list[PageDiff] = []
    total_add = total_del = used = compared = 0
    truncated = False
    last_old = len(old_pages) - 1

    for oi, ni in pairs:
        label = "Verification page (QR code)" if oi == last_old else None
        if oi is None:
            compared += 1
            rows = [DiffRow(op="add", new_no=k + 1, text=t) for k, t in enumerate(new_text[ni])]
            page = PageDiff(status="added", new_page=ni + 1, label=label, additions=len(rows), rows=rows,
                            note=None if rows else "A new page without text was added.")
        elif ni is None:
            compared += 1
            texts = [REMOVED_UNKNOWN] * len(old_keys[oi]) if hashed else old_keys[oi]
            rows = [DiffRow(op="del", old_no=k + 1, text=t) for k, t in enumerate(texts)]
            page = PageDiff(status="removed", old_page=oi + 1, label=label, deletions=len(rows), rows=rows,
                            note=None if rows else "A page without text was removed.")
        elif same_page is not None and same_page(oi, ni):
            # Merkle hashes match: this page is untouched, so its lines are never compared or sent.
            page = PageDiff(status="unchanged", old_page=oi + 1, new_page=ni + 1, label=label)
        else:
            compared += 1
            rows = _line_rows(old_keys[oi], None if hashed else old_keys[oi], new_keys[ni], new_text[ni])
            adds = sum(r.op == "add" for r in rows)
            dels = sum(r.op == "del" for r in rows)
            note = None
            status = "changed" if adds or dels else "unchanged"
            if status == "unchanged" and old_pages[oi]["fp"] != new_fps[ni]:
                status = "changed"
                note = ("The text is identical, but the page is drawn differently. "
                        "An image, shape, position or hidden layer may have been edited.")
            page = PageDiff(status=status, old_page=oi + 1, new_page=ni + 1, label=label,
                            additions=adds, deletions=dels, rows=rows, note=note)
        total_add += page.additions
        total_del += page.deletions
        if used + len(page.rows) > MAX_ROWS:
            page.rows, truncated = page.rows[: max(0, MAX_ROWS - used)], True
        used += len(page.rows)
        pages.append(page)

    notes = _metadata_notes(snap["meta"], pdf_meta(reader))
    if hashed:
        notes.insert(0, "Removed lines are counted but not shown: this document keeps no copy of its text.")
    if not intact:
        notes.insert(0, BROKEN_SNAPSHOT)
    report = DiffReport(kind="text", additions=total_add, deletions=total_del, pages=pages,
                        notes=notes, truncated=truncated)
    if tree_mode:
        report.method = "merkle"
        report.merkle = MerkleInfo(root=snap.get("root", "")[:16], leaf_kind="pages", leaves=len(old_pages),
                                   compared=compared, snapshot_intact=intact)
    return report


# ---- images ---------------------------------------------------------------
def _regions(hot: set[tuple[int, int]], gw: int, gh: int) -> list[ImageRegion]:
    """Join touching changed cells into boxes. Cells up to two apart count as one change."""
    boxes, seen = [], set()
    for start in sorted(hot):
        if start in seen:
            continue
        stack, group = [start], []
        seen.add(start)
        while stack:
            x, y = stack.pop()
            group.append((x, y))
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    nb = (x + dx, y + dy)
                    if nb in hot and nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        xs, ys = [c[0] for c in group], [c[1] for c in group]
        boxes.append((min(xs), min(ys), max(xs) + 1, max(ys) + 1))
    boxes.sort(key=lambda b: (b[1], b[0]))
    return [
        ImageRegion(x=round(x0 / gw, 4), y=round(y0 / gh, 4), w=round((x1 - x0) / gw, 4), h=round((y1 - y0) / gh, 4))
        for x0, y0, x1, y1 in boxes[:40]
    ]


def _image_report(snap: dict, changed: bytes) -> DiffReport:
    tw, th = snap["tw"], snap["th"]
    with Image.open(BytesIO(changed)) as im:
        new_w, new_h = im.size
    notes: list[str] = []
    if (new_w, new_h) != (snap["w"], snap["h"]):
        notes.append(f"The image size changed from {snap['w']}×{snap['h']} to {new_w}×{new_h}.")
    old, new = snap["thumb"], thumbnail(changed, tw, th)

    # Step 1: a Merkle tree over the 8x8 tiles points at the tiles that differ.
    old_tree, new_tree = MerkleTree(tile_leaves(old, tw, th)), MerkleTree(tile_leaves(new, tw, th))
    intact = "root" not in snap or old_tree.root.hex() == snap["root"]
    cols, _ = tile_grid(tw, th)
    candidates = old_tree.changed(new_tree)
    # Step 2: inside those tiles only, keep pixels that moved clearly. This ignores encoding noise.
    hot = set()
    for idx in candidates:
        tx, ty = idx % cols, idx // cols
        for y in range(ty * TILE, min(th, (ty + 1) * TILE)):
            for x in range(tx * TILE, min(tw, (tx + 1) * TILE)):
                if abs(old[y * tw + x] - new[y * tw + x]) > PIXEL_THRESHOLD:
                    hot.add((x, y))
    regions = _regions(hot, tw, th) if hot else []
    if not regions and not notes:
        notes.append("No visible difference was found. Only the hidden data or the file encoding was changed.")
    if not intact:
        notes.insert(0, BROKEN_SNAPSHOT)
    image = ImageDiff(
        width=new_w, height=new_h, original_width=snap["w"], original_height=snap["h"],
        changed_percent=round(len(hot) * 100 / (tw * th), 3), regions=regions,
    )
    return DiffReport(
        kind="image", notes=notes, image=image, method="merkle",
        merkle=MerkleInfo(root=old_tree.root.hex()[:16], leaf_kind="tiles", leaves=len(old_tree),
                          compared=len(candidates), snapshot_intact=intact),
    )
