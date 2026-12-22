"use client";

import { CheckCircle2, Clock, ShieldAlert, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import FileDropzone from "@/components/FileDropzone";
import { api, ApiError, sha256Hex, UPLOAD_ACCEPT } from "@/lib/api";
import type { PublicCheck } from "@/lib/types";

type CopyResult = { ok: boolean; viaServer: boolean };

export default function CheckPage() {
  const { id } = useParams<{ id: string }>();
  const [record, setRecord] = useState<PublicCheck | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [copy, setCopy] = useState<CopyResult | null>(null);
  const [copyError, setCopyError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getCheck(id).then(setRecord).catch((e) => setError(e instanceof ApiError ? e.message : "Could not load the record."));
  }, [id]);

  const checkCopy = async (f: File) => {
    setFile(f);
    setCopy(null);
    setCopyError(null);
    if (!record?.final_hash) return;
    setBusy(true);
    try {
      const local = await sha256Hex(f); // never leaves the browser when Web Crypto is available
      if (local !== null) {
        setCopy({ ok: local === record.final_hash, viaServer: false });
      } else {
        const res = await api.verifyPdf(f); // plain-http fallback
        setCopy({ ok: res.valid && res.document_id === record.document_id, viaServer: true });
      }
    } catch (e) {
      setCopyError(e instanceof ApiError ? e.message : "Could not check this file.");
    } finally {
      setBusy(false);
    }
  };

  if (error) {
    return (
      <div className="card mx-auto max-w-lg">
        <h1 className="font-serif text-2xl font-semibold">No record found</h1>
        <p className="mt-2 text-muted">{error} Check that the link is from SignSafe.</p>
        <Link href="/verify" className="btn btn-secondary mt-4">Verify a file instead</Link>
      </div>
    );
  }
  if (!record) return <div className="mx-auto h-40 max-w-2xl animate-pulse rounded-xl bg-line" aria-label="Loading" />;

  const intact = record.signed && record.seal_valid === true && record.audit_chain_intact;
  const state = !record.signed ? "pending" : intact ? "intact" : "altered";
  const banner = {
    intact: { cls: "bg-seal-soft text-seal", Icon: CheckCircle2, title: "Sealed record intact", text: "This document was signed and its record has not been altered." },
    altered: { cls: "bg-alarm-soft text-alarm", Icon: ShieldAlert, title: "Record altered", text: "The stored record does not pass its checks. Do not trust this document." },
    pending: { cls: "bg-surface text-ink border border-line", Icon: Clock, title: "Not signed yet", text: "This document has been uploaded but nobody has signed it." },
  }[state];

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className={`flex items-start gap-4 rounded-xl px-6 py-7 ${banner.cls}`} aria-live="polite">
        <banner.Icon className="mt-1 h-9 w-9 shrink-0" aria-hidden />
        <div>
          <h1 className="font-serif text-3xl font-semibold">{banner.title}</h1>
          <p className="mt-1">{banner.text}</p>
        </div>
      </div>

      <dl className="card grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        <div><dt className="text-muted">Document</dt><dd className="font-medium">{record.filename}</dd></div>
        <div><dt className="text-muted">Signed by</dt><dd className="font-medium">{record.signer_hint ?? "Not signed"}</dd></div>
        <div><dt className="text-muted">Signed at</dt><dd className="font-medium">{record.signed_at ? new Date(record.signed_at).toLocaleString() : "Not signed"}</dd></div>
        <div><dt className="text-muted">Fingerprint (SHA-256)</dt><dd className="font-mono text-xs">{record.final_hash ? `${record.final_hash.slice(0, 16)}…` : "None yet"}</dd></div>
      </dl>

      {record.final_hash && (
        <section className="space-y-3">
          <div>
            <h2 className="font-serif text-xl font-semibold">Check your copy</h2>
            <p className="mt-1 text-sm text-muted">
              This page shows the stored record. To find out whether the file in your hands was changed, select it here.
              It is compared in your browser and not uploaded.
            </p>
          </div>
          <FileDropzone file={file} onFile={checkCopy} accept={UPLOAD_ACCEPT} hint="Select the file you received" />
          {busy && <p className="text-sm text-muted">Checking…</p>}
          {copyError && <p role="alert" className="text-sm text-alarm">{copyError}</p>}
          {copy && (
            <div
              aria-live="polite"
              className={`flex items-start gap-3 rounded-xl px-5 py-5 ${copy.ok ? "bg-seal-soft text-seal" : "bg-alarm-soft text-alarm"}`}
            >
              {copy.ok ? <CheckCircle2 className="h-7 w-7 shrink-0" aria-hidden /> : <XCircle className="h-7 w-7 shrink-0" aria-hidden />}
              <div>
                <p className="font-serif text-3xl font-semibold">{copy.ok ? "Valid" : "Tampered"}</p>
                <p className="mt-1 text-sm">
                  {copy.ok ? "This file is identical to the sealed original." : "This file is not the sealed original. It was changed, or it belongs to a different document."}
                  {copy.viaServer && " (Checked by the server because this page is not on a secure connection.)"}
                </p>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
