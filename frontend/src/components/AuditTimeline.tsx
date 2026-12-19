import { ShieldAlert, ShieldCheck } from "lucide-react";
import type { AuditResponse } from "@/lib/types";

const LABELS: Record<string, string> = {
  document_uploaded: "Document uploaded",
  link_opened: "Signing link opened",
  otp_sent: "Verification code sent",
  otp_failed: "Wrong or expired code entered",
  otp_verified: "Email verified",
  document_signed: "Document signed",
  document_verified: "Document verified",
  tamper_detected: "Altered copy detected",
};

export default function AuditTimeline({ audit }: { audit: AuditResponse }) {
  return (
    <section aria-label="Audit trail">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-serif text-xl">Audit trail</h2>
        {audit.chain_intact ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-seal-soft px-3 py-1 text-sm font-medium text-seal">
            <ShieldCheck className="h-4 w-4" aria-hidden /> Chain intact
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-alarm-soft px-3 py-1 text-sm font-medium text-alarm">
            <ShieldAlert className="h-4 w-4" aria-hidden /> Chain broken at event {audit.broken_at}
          </span>
        )}
      </div>
      <ol className="divide-y divide-line rounded-lg border border-line bg-surface">
        {audit.events.map((e) => (
          <li
            key={e.id}
            className={`flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 px-4 py-3 ${
              audit.broken_at === e.id ? "bg-alarm-soft" : ""
            }`}
          >
            <div>
              <p className="font-medium">{LABELS[e.event_type] ?? e.event_type}</p>
              <p className="text-sm text-muted">{new Date(e.created_at).toLocaleString()}</p>
            </div>
            <code className="font-mono text-xs text-muted" title={e.event_hash}>
              {e.short_hash}
            </code>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-sm text-muted">
        Each event stores the hash of the one before it, so editing any past event breaks every link after it.
      </p>
    </section>
  );
}
