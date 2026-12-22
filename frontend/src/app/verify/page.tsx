"use client";

import { useState } from "react";
import FileDropzone from "@/components/FileDropzone";
import VerifyResult from "@/components/VerifyResult";
import { api, ApiError, checkSigned, UPLOAD_ACCEPT } from "@/lib/api";
import type { VerifyResponse } from "@/lib/types";

export default function VerifyPage() {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<VerifyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const pick = (f: File) => {
    const problem = checkSigned(f);
    setResult(null);
    setError(problem);
    setFile(problem ? null : f);
  };

  const run = async () => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await api.verifyPdf(file));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verification failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto space-y-6">
      <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">Verify a file</h1>
        <p className="mt-2 text-muted">Upload a file you downloaded from SignSafe to check it has not been changed.</p>
      </div>
      <FileDropzone file={file} onFile={pick} accept={UPLOAD_ACCEPT} hint="PDF, PNG, JPG or WEBP" />
      {error && <p role="alert" className="text-sm text-alarm">{error}</p>}
      <button type="button" onClick={run} disabled={!file || busy} className="btn btn-primary">
        {busy ? "Checking…" : "Verify this file"}
      </button>
      </div>
      {result && <VerifyResult result={result} file={file} />}
    </div>
  );
}
