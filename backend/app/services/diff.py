"""Explain WHAT changed between the sealed original and a file that no longer matches it.

PDFs are compared the way git compares code: page by page, line by line, with the exact
changed words marked inside a changed line. Images are compared pixel by pixel and the
changed areas are returned as boxes. Anything else falls back to a byte-level summary.
"""
import difflib
import hashlib
import re
from io import BytesIO

from PIL import Image, ImageChops
from pypdf import PdfReader

from app.schemas import DiffPart, DiffReport, DiffRow, ImageDiff, ImageRegion, PageDiff
from app.services.images import image_type

MAX_ROWS = 6000  # keeps the response (and the page) small for very long documents
WORD = re.compile(r"\s+|\w+|[^\w\s]", re.UNICODE)
SIGNSAFE_KEYS = ("/SignSafeSigner", "/SignSafeSignedAt", "/SignSafeSignature")


# ---- public entry ---------------------------------------------------------
def build_diff(original: bytes, changed: bytes) -> DiffReport:
    if image_type(original) and image_type(changed):
        try:
            return _image_report(original, changed)
        except Exception:
            return _binary_report(original, changed)
    if original.startswith(b"%PDF-") and changed.startswith(b"%PDF-"):
        try:
            return _pdf_report(original, changed)
        except Exception:
            return _binary_report(original, changed)
    return _binary_report(original, changed)


def change_score(report: DiffReport) -> int:
    """How big the change is. Used to pick the best original when two could match."""
    score = report.additions + report.deletions + len(report.notes)
    if report.image:
        score += int(report.image.changed_percent * 100) + len(report.image.regions)
    return score


# ---- PDF ------------------------------------------------------------------
def _page_lines(page) -> list[str]:
    try:
        text = page.extract_text() or ""
    except Exception:
        text = ""
    return [ln.rstrip() for ln in text.splitlines() if ln.strip()]


def _page_fingerprint(page) -> str:
    """Hash of what the page draws (content stream + images), to catch non-text edits."""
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
    return h.hexdigest()


def _split_words(old: str, new: str) -> tuple[list[DiffPart], list[DiffPart]]:
    a, b = WORD.findall(old), WORD.findall(new)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    left: list[DiffPart] = []
    right: list[DiffPart] = []

    def push(target: list[DiffPart], text: str, changed: bool) -> None:
        if not text:
            return
        if target and target[-1].changed == changed:
            target[-1].text += text
        else:
            target.append(DiffPart(text=text, changed=changed))

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        same = tag == "equal"
        push(left, "".join(a[i1:i2]), not same)
        push(right, "".join(b[j1:j2]), not same)
    return left, right


def _line_rows(old: list[str], new: list[str]) -> list[DiffRow]:
    rows: list[DiffRow] = []
    sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                rows.append(DiffRow(op="context", old_no=i1 + k + 1, new_no=j1 + k + 1, text=old[i1 + k]))
            continue
        dels = [DiffRow(op="del", old_no=i + 1, text=old[i]) for i in range(i1, i2)]
        adds = [DiffRow(op="add", new_no=j + 1, text=new[j]) for j in range(j1, j2)]
        # A line that was edited (not replaced outright) gets its changed words marked.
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


def _metadata(reader: PdfReader) -> dict[str, str]:
    try:
        return {str(k): str(v) for k, v in (reader.metadata or {}).items()}
    except Exception:
        return {}


def _metadata_notes(old: dict[str, str], new: dict[str, str]) -> list[str]:
    notes = []
    for key in sorted(set(old) | set(new)):
        before, after = old.get(key), new.get(key)
        if before == after:
            continue
        name = key.lstrip("/")
        if key in SIGNSAFE_KEYS:  # never print the signature image or signer details
            what = "removed" if after is None else "added" if before is None else "changed"
            notes.append(f"The hidden signature field {name} was {what}.")
        elif before is None:
            notes.append(f"Document property {name} was added: {after[:80]}")
        elif after is None:
            notes.append(f"Document property {name} was removed (was: {before[:80]}).")
        else:
            notes.append(f"Document property {name} changed from {before[:80]} to {after[:80]}.")
    return notes


def _pdf_report(original: bytes, changed: bytes) -> DiffReport:
    old_reader, new_reader = PdfReader(BytesIO(original)), PdfReader(BytesIO(changed))
    old_pages, new_pages = list(old_reader.pages), list(new_reader.pages)
    old_text = [_page_lines(p) for p in old_pages]
    new_text = [_page_lines(p) for p in new_pages]

    pages: list[PageDiff] = []
    notes: list[str] = []
    total_add = total_del = used = 0
    truncated = False
    last_old = len(old_pages) - 1

    for oi, ni in _align_pages(["\n".join(t) for t in old_text], ["\n".join(t) for t in new_text]):
        label = "Verification page (QR code)" if oi == last_old else None
        if oi is None:
            rows = [DiffRow(op="add", new_no=k + 1, text=t) for k, t in enumerate(new_text[ni])]
            page = PageDiff(status="added", new_page=ni + 1, label=label, additions=len(rows), rows=rows,
                            note=None if rows else "A new page without text was added.")
        elif ni is None:
            rows = [DiffRow(op="del", old_no=k + 1, text=t) for k, t in enumerate(old_text[oi])]
            page = PageDiff(status="removed", old_page=oi + 1, label=label, deletions=len(rows), rows=rows,
                            note=None if rows else "A page without text was removed.")
        else:
            rows = _line_rows(old_text[oi], new_text[ni])
            adds = sum(r.op == "add" for r in rows)
            dels = sum(r.op == "del" for r in rows)
            note = None
            status = "changed" if adds or dels else "unchanged"
            if status == "unchanged" and _page_fingerprint(old_pages[oi]) != _page_fingerprint(new_pages[ni]):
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

    notes += _metadata_notes(_metadata(old_reader), _metadata(new_reader))
    return DiffReport(kind="text", additions=total_add, deletions=total_del, pages=pages,
                      notes=notes, truncated=truncated)


# ---- images ---------------------------------------------------------------
def _regions(mask: Image.Image) -> list[ImageRegion]:
    """Group changed pixels into boxes: shrink to a coarse grid, then join touching cells."""
    w, h = mask.size
    gw = min(48, w)
    gh = max(1, min(96, round(gw * h / w)))
    cells = mask.resize((gw, gh), Image.BOX).load()
    hot = {(x, y) for y in range(gh) for x in range(gw) if cells[x, y] >= 6}

    def near(cell):  # touching, or one cell apart, counts as the same change
        x, y = cell
        return ((x + dx, y + dy) for dx in range(-2, 3) for dy in range(-2, 3))

    boxes, seen = [], set()
    for start in sorted(hot):
        if start in seen:
            continue
        stack, group = [start], []
        seen.add(start)
        while stack:
            cell = stack.pop()
            group.append(cell)
            for nb in near(cell):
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


def _image_report(original: bytes, changed: bytes) -> DiffReport:
    with Image.open(BytesIO(original)) as a0, Image.open(BytesIO(changed)) as b0:
        a, b = a0.convert("RGBA"), b0.convert("RGBA")
    notes: list[str] = []
    if a.size != b.size:
        notes.append(f"The image size changed from {a.width}×{a.height} to {b.width}×{b.height}.")
        a = a.resize(b.size)
    diff = ImageChops.difference(a, b)
    strongest = ImageChops.lighter(ImageChops.lighter(*diff.split()[:2]), ImageChops.lighter(*diff.split()[2:]))
    mask = strongest.point(lambda v: 255 if v > 40 else 0)
    changed_px = mask.histogram()[255]
    percent = round(changed_px * 100 / (b.width * b.height), 3)
    regions = _regions(mask) if changed_px else []
    if not regions and not notes:
        notes.append("No visible pixel differs. Only the hidden data or the file encoding was changed.")
    with Image.open(BytesIO(original)) as o:
        original_size = o.size
    image = ImageDiff(width=b.width, height=b.height, original_width=original_size[0],
                      original_height=original_size[1], changed_percent=percent, regions=regions)
    return DiffReport(kind="image", notes=notes, image=image)


# ---- anything else --------------------------------------------------------
def _binary_report(original: bytes, changed: bytes) -> DiffReport:
    notes = []
    if len(original) != len(changed):
        notes.append(f"The file size changed from {len(original):,} to {len(changed):,} bytes.")
    first = next((i for i, (x, y) in enumerate(zip(original, changed)) if x != y), None)
    if first is not None:
        notes.append(f"The first differing byte is at position {first:,}.")
    notes.append("This file could not be read as a document, so lines cannot be compared.")
    return DiffReport(kind="binary", notes=notes)
