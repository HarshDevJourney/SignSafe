"use client";

import { ChevronDown, ChevronRight, ChevronsUpDown, FileDiff, GitMerge, TriangleAlert } from "lucide-react";
import { Fragment, useEffect, useMemo, useState } from "react";
import type { DiffReport, DiffRow, ImageDiff, MerkleInfo, PageDiff } from "@/lib/types";

const CONTEXT = 3; // unchanged lines kept around each change, like git

/* ---- small pieces ---------------------------------------------------- */

function Stat({ add, del }: { add: number; del: number }) {
  const total = add + del;
  const greens = total ? Math.round((add / total) * 5) : 0;
  return (
    <span className="inline-flex items-center gap-2 font-mono text-xs">
      <span className="font-semibold text-[color:var(--add-ink)]">+{add}</span>
      <span className="font-semibold text-[color:var(--del-ink)]">−{del}</span>
      <span className="flex gap-px" aria-hidden>
        {Array.from({ length: 5 }, (_, i) => (
          <span
            key={i}
            className="h-2 w-2 rounded-[2px]"
            style={{ background: !total ? "var(--line)" : i < greens ? "#2da44e" : "#cf222e" }}
          />
        ))}
      </span>
    </span>
  );
}

function Line({ row }: { row: DiffRow }) {
  const sign = row.op === "add" ? "+" : row.op === "del" ? "−" : "";
  const label = row.op === "add" ? "Added: " : row.op === "del" ? "Removed: " : "";
  return (
    <tr className={row.op === "add" ? "diff-add" : row.op === "del" ? "diff-del" : ""}>
      <td className="diff-num">{row.old_no ?? ""}</td>
      <td className="diff-num">{row.new_no ?? ""}</td>
      <td className="diff-sign" aria-hidden>{sign}</td>
      <td className="diff-text">
        <span className="sr-only">{label}</span>
        {row.parts
          ? row.parts.map((p, i) => (p.changed ? <mark key={i}>{p.text}</mark> : <Fragment key={i}>{p.text}</Fragment>))
          : row.text}
      </td>
    </tr>
  );
}

type Block = { kind: "rows"; rows: DiffRow[] } | { kind: "fold"; id: number; rows: DiffRow[] };

/** Collapse long runs of unchanged lines, keeping CONTEXT lines next to each change. */
function toBlocks(rows: DiffRow[], foldAll: boolean): Block[] {
  const blocks: Block[] = [];
  let i = 0;
  while (i < rows.length) {
    if (rows[i].op !== "context") {
      const start = i;
      while (i < rows.length && rows[i].op !== "context") i++;
      blocks.push({ kind: "rows", rows: rows.slice(start, i) });
      continue;
    }
    const start = i;
    while (i < rows.length && rows[i].op === "context") i++;
    const run = rows.slice(start, i);
    const keepHead = foldAll || start === 0 ? 0 : CONTEXT;
    const keepTail = foldAll || i === rows.length ? 0 : CONTEXT;
    if (run.length <= keepHead + keepTail + (foldAll ? 0 : 1)) {
      blocks.push({ kind: "rows", rows: run }); // too short to be worth folding
      continue;
    }
    if (keepHead) blocks.push({ kind: "rows", rows: run.slice(0, keepHead) });
    blocks.push({ kind: "fold", id: start + keepHead, rows: run.slice(keepHead, run.length - keepTail) });
    if (keepTail) blocks.push({ kind: "rows", rows: run.slice(run.length - keepTail) });
  }
  return blocks;
}

type PageItem = { kind: "page"; page: PageDiff } | { kind: "run"; from: number; to: number; count: number };

/** Fold runs of identical pages that carry no lines into one short line. */
function groupPages(pages: PageDiff[]): PageItem[] {
  const out: PageItem[] = [];
  let run: PageDiff[] = [];
  const flush = () => {
    if (run.length >= 2) {
      const first = run[0].new_page ?? run[0].old_page ?? 0;
      const last = run[run.length - 1].new_page ?? run[run.length - 1].old_page ?? 0;
      out.push({ kind: "run", from: first, to: last, count: run.length });
    } else run.forEach((page) => out.push({ kind: "page", page }));
    run = [];
  };
  for (const page of pages) {
    if (page.status === "unchanged" && page.rows.length === 0 && !page.label) run.push(page);
    else {
      flush();
      out.push({ kind: "page", page });
    }
  }
  flush();
  return out;
}

/* ---- one page, shown like one file in a pull request ------------------ */

const STATUS: Record<PageDiff["status"], { text: string; cls: string }> = {
  changed: { text: "Modified", cls: "bg-[#fff8c5] text-[#7d4e00]" },
  added: { text: "Added", cls: "bg-[color:var(--add-row)] text-[color:var(--add-ink)]" },
  removed: { text: "Removed", cls: "bg-[color:var(--del-row)] text-[color:var(--del-ink)]" },
  unchanged: { text: "No changes", cls: "bg-[#f1f0ee] text-muted" },
};

function PageCard({ page, changesOnly }: { page: PageDiff; changesOnly: boolean }) {
  const [open, setOpen] = useState(page.status !== "unchanged");
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const blocks = useMemo(() => toBlocks(page.rows, changesOnly), [page.rows, changesOnly]);
  const number = page.new_page ?? page.old_page;
  const moved = page.old_page && page.new_page && page.old_page !== page.new_page;
  const st = STATUS[page.status];

  return (
    <section className="overflow-hidden rounded-xl border border-line bg-surface">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 bg-[#f6f5f3] px-4 py-2.5 text-left"
      >
        {open ? <ChevronDown className="h-4 w-4 shrink-0" aria-hidden /> : <ChevronRight className="h-4 w-4 shrink-0" aria-hidden />}
        <span className="font-semibold">Page {number}</span>
        {moved && <span className="text-xs text-muted">(was page {page.old_page})</span>}
        {page.label && <span className="text-sm text-muted">{page.label}</span>}
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${st.cls}`}>{st.text}</span>
        <span className="ml-auto">
          <Stat add={page.additions} del={page.deletions} />
        </span>
      </button>

      {open && (
        <div>
          {page.note && (
            <p className="flex items-start gap-2 border-t border-line bg-[#fff8c5]/60 px-4 py-2.5 text-sm text-[#7d4e00]">
              <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> {page.note}
            </p>
          )}
          {page.status === "unchanged" && page.rows.length === 0 && (
            <p className="border-t border-line px-4 py-2.5 text-sm text-muted">
              This page is identical. Its hash matches, so its lines are not listed.
            </p>
          )}
          {page.rows.length > 0 && (
            <div className="overflow-x-auto border-t border-line">
              <table className="diff-table">
                <caption className="sr-only">Line changes on page {number}</caption>
                <colgroup>
                  <col className="w-12" /><col className="w-12" /><col className="w-6" /><col />
                </colgroup>
                <tbody>
                  {blocks.map((b, bi) =>
                    b.kind === "rows" || expanded.has(b.id) ? (
                      b.rows.map((r, ri) => <Line key={`${bi}-${ri}`} row={r} />)
                    ) : (
                      <tr key={`${bi}-fold`}>
                        <td colSpan={4} className="bg-[#ddf4ff] p-0">
                          <button
                            type="button"
                            onClick={() => setExpanded(new Set(expanded).add(b.id))}
                            className="flex w-full items-center gap-2 px-4 py-1 text-left font-sans text-xs text-[#0550ae] hover:bg-[#b6e3ff]"
                          >
                            <ChevronsUpDown className="h-3.5 w-3.5" aria-hidden />
                            Show {b.rows.length} unchanged {b.rows.length === 1 ? "line" : "lines"}
                          </button>
                        </td>
                      </tr>
                    ),
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

/* ---- images: boxes drawn on the picture the person is looking at ------- */

function ImageChanges({ image, file }: { image: ImageDiff; file: File | null }) {
  const [url, setUrl] = useState<string | null>(null);
  const [active, setActive] = useState<number | null>(null);
  const [show, setShow] = useState(true);

  useEffect(() => {
    if (!file) return;
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);

  return (
    <div className="grid gap-4 md:grid-cols-[1fr_16rem]">
      <div className="overflow-hidden rounded-xl border border-line bg-surface">
        <div className="flex items-center justify-between border-b border-line bg-[#f6f5f3] px-4 py-2.5 text-sm">
          <span className="font-semibold">Your file</span>
          <label className="flex cursor-pointer items-center gap-2">
            <input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} />
            Highlight changes
          </label>
        </div>
        <div className="relative">
          {url && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={url} alt="The file you uploaded" className="block h-auto w-full" />
          )}
          {show &&
            image.regions.map((r, i) => (
              <button
                key={i}
                type="button"
                aria-label={`Changed area ${i + 1}`}
                onMouseEnter={() => setActive(i)}
                onMouseLeave={() => setActive(null)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
                className="absolute rounded-sm border-2 border-[#cf222e] transition-colors"
                style={{
                  left: `${r.x * 100}%`, top: `${r.y * 100}%`, width: `${r.w * 100}%`, height: `${r.h * 100}%`,
                  background: active === i ? "rgba(207,34,46,.35)" : "rgba(207,34,46,.15)",
                }}
              >
                <span className="absolute -left-0.5 -top-6 rounded bg-[#cf222e] px-1.5 text-xs font-semibold text-white">{i + 1}</span>
              </button>
            ))}
        </div>
      </div>

      <aside className="rounded-xl border border-line bg-surface p-4 text-sm">
        <p className="font-semibold">{image.changed_percent}% of the pixels changed</p>
        <p className="mt-1 text-muted">
          {image.regions.length === 0
            ? "No area stands out."
            : `${image.regions.length} changed ${image.regions.length === 1 ? "area" : "areas"} marked in red.`}
        </p>
        <ol className="mt-3 space-y-1">
          {image.regions.map((r, i) => (
            <li key={i}>
              <button
                type="button"
                onMouseEnter={() => setActive(i)}
                onMouseLeave={() => setActive(null)}
                className="flex w-full items-center gap-2 rounded-md px-2 py-1 text-left hover:bg-[color:var(--del-row)]"
              >
                <span className="flex h-5 w-5 items-center justify-center rounded bg-[#cf222e] text-xs font-semibold text-white">{i + 1}</span>
                {Math.round(r.w * 100)}% × {Math.round(r.h * 100)}% of the image
              </button>
            </li>
          ))}
        </ol>
      </aside>
    </div>
  );
}

function MerkleNote({ info }: { info: MerkleInfo }) {
  const unit = info.leaf_kind === "pages" ? "pages" : "tiles";
  const what =
    info.leaf_kind === "pages"
      ? `Only ${info.compared} of ${info.leaves} pages were compared line by line.`
      : `${info.compared} of ${info.leaves} tiles differed, and only those were examined.`;
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border border-line bg-surface px-4 py-2.5 text-sm text-muted">
      <GitMerge className="h-4 w-4 shrink-0" aria-hidden />
      <span>
        Checked with a Merkle tree over {info.leaves} {unit}. {what}
      </span>
      <code className="rounded bg-[#f1f0ee] px-1.5 text-xs">root {info.root}…</code>
    </p>
  );
}

/* ---- the whole report ------------------------------------------------- */

export default function DiffView({ diff, file }: { diff: DiffReport; file: File | null }) {
  const [changesOnly, setChangesOnly] = useState(false);
  const changedPages = diff.pages.filter((p) => p.status !== "unchanged").length;

  return (
    <section aria-label="What changed" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 font-serif text-2xl font-semibold">
          <FileDiff className="h-6 w-6" aria-hidden /> What changed
        </h2>
        {diff.kind === "text" && (
          <div className="flex flex-wrap items-center gap-4 text-sm">
            <span className="text-muted">
              {changedPages} of {diff.pages.length} pages changed
            </span>
            <Stat add={diff.additions} del={diff.deletions} />
            <label className="flex cursor-pointer items-center gap-2">
              <input type="checkbox" checked={changesOnly} onChange={(e) => setChangesOnly(e.target.checked)} />
              Hide unchanged lines
            </label>
          </div>
        )}
      </div>

      {diff.kind === "text" && (
        <p className="flex flex-wrap items-center gap-3 text-sm text-muted">
          <span className="inline-flex items-center gap-1.5"><span className="h-3 w-3 rounded-sm" style={{ background: "var(--del-gutter)" }} /> Removed from the signed original</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-3 w-3 rounded-sm" style={{ background: "var(--add-gutter)" }} /> Added in your copy</span>
        </p>
      )}

      {diff.merkle && <MerkleNote info={diff.merkle} />}

      {diff.notes.length > 0 && (
        <ul className="space-y-1 rounded-xl border border-[#d4a72c]/40 bg-[#fff8c5]/60 px-4 py-3 text-sm text-[#7d4e00]">
          {diff.notes.map((n, i) => (
            <li key={i} className="flex items-start gap-2">
              <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> {n}
            </li>
          ))}
        </ul>
      )}

      {diff.kind === "text" && (
        <div className="space-y-3">
          {groupPages(diff.pages).map((item, i) =>
            item.kind === "run" ? (
              <p key={i} className="rounded-xl border border-line bg-surface px-4 py-2.5 text-sm text-muted">
                {item.from === item.to ? `Page ${item.from}` : `Pages ${item.from} to ${item.to}`}: identical
                {item.count > 1 ? ` (${item.count} pages)` : ""}. Their hashes match, so they are not listed.
              </p>
            ) : (
              <PageCard key={i} page={item.page} changesOnly={changesOnly} />
            ),
          )}
          {diff.truncated && <p className="text-sm text-muted">This document is long, so only the first part is shown.</p>}
        </div>
      )}

      {diff.kind === "image" && diff.image && <ImageChanges image={diff.image} file={file} />}
    </section>
  );
}
