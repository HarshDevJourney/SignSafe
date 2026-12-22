"use client";

import { CheckCircle2, Download } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import AuditTimeline from "@/components/AuditTimeline";
import { api, ApiError } from "@/lib/api";
import type { AuditResponse } from "@/lib/types";

export default function DonePage() {
  const { id } = useParams<{ id: string }>();
  const [audit, setAudit] = useState<AuditResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getAudit(id)
      .then(setAudit)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load the audit trail."));
  }, [id]);

  if (error) return <p role="alert" className="mx-auto max-w-2xl text-alarm">{error}</p>;
  if (!audit) return <div className="mx-auto h-40 max-w-2xl animate-pulse rounded-xl bg-line" aria-label="Loading" />;

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div className="card flex flex-col items-start gap-4 shadow-sm sm:flex-row sm:items-center">
        <CheckCircle2 className="h-12 w-12 shrink-0 text-seal" aria-hidden />
        <div className="flex-1">
          <h1 className="font-serif text-2xl font-semibold">Done</h1>
          <p className="mt-1 text-muted">
            {audit.filename} has been signed.{" "}
            {audit.is_image ? "It keeps its name and format, with no QR code or extra page." : "It keeps its name, and a last page holds a QR code anyone can scan to check it."}
          </p>
        </div>
        <div className="flex flex-col gap-2">
          <div className="flex gap-3">
            {audit.download_available && (
              <a href={api.downloadUrl(id)} className="btn btn-primary">
                <Download className="h-4 w-4" aria-hidden /> Download {audit.is_image ? "image" : "PDF"}
              </a>
            )}
            <Link href={`/check/${id}`} className="btn btn-secondary">Public check page</Link>
          </div>
          {audit.download_available && audit.download_expires_at && (
            <p className="text-xs text-muted">
              Save it now. This download is removed on {new Date(audit.download_expires_at).toLocaleDateString()}.
            </p>
          )}
        </div>
      </div>
      {!audit.download_available && (
        <p className="rounded-xl border border-line bg-surface px-4 py-3 text-sm text-muted">
          We no longer keep a copy of the signed file. A copy you saved can still be checked on the Verify page, and any
          change to it will be shown.
        </p>
      )}
      <AuditTimeline audit={audit} />
    </div>
  );
}
