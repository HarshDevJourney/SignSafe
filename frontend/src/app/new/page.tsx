"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";
import FileDropzone from "@/components/FileDropzone";
import { api, ApiError, checkUpload, MAILPIT_URL, UPLOAD_ACCEPT } from "@/lib/api";
import type { CreateDocumentResponse } from "@/lib/types";

export default function NewDocumentPage() {
  const [file, setFile] = useState<File | null>(null);
  const [owner, setOwner] = useState("");
  const [signer, setSigner] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<CreateDocumentResponse | null>(null);
  const [copied, setCopied] = useState(false);

  const pick = (f: File) => {
    const problem = checkUpload(f);
    setError(problem);
    setFile(problem ? null : f);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setError("Choose a file first.");
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("owner_email", owner);
      form.append("signer_email", signer);
      setCreated(await api.createDocument(form));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    if (!created) return;
    await navigator.clipboard.writeText(created.signing_link);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (created) {
    return (
      <div className="mx-auto max-w-2xl space-y-6">
        <h1 className="font-serif text-3xl font-semibold">Signing link ready</h1>
        <div className="card space-y-4 shadow-sm">
          <p className="text-sm text-muted">Send this link to {signer}. It works once and expires in 48 hours.</p>
          <div className="flex gap-2">
            <input readOnly className="input font-mono" value={created.signing_link} aria-label="Signing link" />
            <button type="button" onClick={copy} className="btn btn-secondary shrink-0">
              {copied ? <Check className="h-4 w-4" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <a href={created.signing_link} className="btn btn-primary">
            Open the signing page
          </a>
        </div>
        <p className="text-sm text-muted">
          In this demo the verification code is not sent to a real inbox. Read it in{" "}
          <a href={MAILPIT_URL} target="_blank" rel="noreferrer" className="underline">
            Mailpit
          </a>
          .
        </p>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Send a document for signature</h1>
        <p className="mt-2 text-muted">
          You get a one-time link for the signer. After signing, the file keeps its name and format. PDFs get one last page with a QR code; images get no QR code or extra page.
        </p>
      </div>
      <FileDropzone file={file} onFile={pick} accept={UPLOAD_ACCEPT} hint="PDF, PNG, JPG or WEBP, up to 10 MB. Images stay images." />
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label htmlFor="owner" className="label">Your email</label>
          <input id="owner" type="email" required className="input" value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="you@example.com" />
        </div>
        <div>
          <label htmlFor="signer" className="label">Signer&rsquo;s email</label>
          <input id="signer" type="email" required className="input" value={signer} onChange={(e) => setSigner(e.target.value)} placeholder="signer@example.com" />
        </div>
      </div>
      {error && <p role="alert" className="text-sm text-alarm">{error}</p>}
      <button type="submit" disabled={busy || !file} className="btn btn-primary">
        {busy ? "Creating link…" : "Create signing link"}
      </button>
    </form>
  );
}
