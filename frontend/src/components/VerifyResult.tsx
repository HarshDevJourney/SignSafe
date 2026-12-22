import { CheckCircle2, MinusCircle, XCircle } from "lucide-react";
import DiffView from "@/components/DiffView";
import type { VerifyResponse } from "@/lib/types";

function Check({ label, ok, detail, fail, skipped }: { label: string; ok: boolean | null; detail: string; fail?: string; skipped: string }) {
  const Icon = ok === null ? MinusCircle : ok ? CheckCircle2 : XCircle;
  const color = ok === null ? "text-muted" : ok ? "text-seal" : "text-alarm";
  return (
    <li className="flex items-start gap-3 px-4 py-3">
      <Icon className={`mt-0.5 h-5 w-5 shrink-0 ${color}`} aria-hidden />
      <div>
        <p className="font-medium">{label}</p>
        <p className="text-sm text-muted">{ok === null ? skipped : ok ? detail : fail ?? detail}</p>
      </div>
    </li>
  );
}

export default function VerifyResult({ result, file }: { result: VerifyResponse; file: File | null }) {
  const skipped = result.diff ? "Skipped: this file no longer matches the sealed copy." : "Not checked: no matching record.";
  return (
    <div aria-live="polite">
      <div
        className={`flex items-start gap-4 rounded-xl px-6 py-8 ${result.valid ? "bg-seal-soft text-seal" : "bg-alarm-soft text-alarm"}`}
      >
        {result.valid ? <CheckCircle2 className="mt-1 h-10 w-10 shrink-0" aria-hidden /> : <XCircle className="mt-1 h-10 w-10 shrink-0" aria-hidden />}
        <div>
        <p className="font-serif text-5xl font-semibold">{result.valid ? "Valid" : "Tampered"}</p>
        <p className="mt-2 text-base">{result.message}</p>
        {result.filename && (
          <p className="mt-1 text-sm opacity-80">
            {result.filename}
            {result.signer_email ? `, signed by ${result.signer_email}` : ""}
          </p>
        )}
        </div>
      </div>
      <ul className="mt-4 divide-y divide-line rounded-xl border border-line bg-surface">
        <Check label="File hash matches" ok={result.file_hash_matches} detail="This exact file was signed here." fail="This file differs from the one that was signed." skipped={skipped} />
        <Check label="Server seal valid" ok={result.seal_valid} detail="The Ed25519 seal matches the signed hash." fail="The seal does not match the signed hash." skipped={skipped} />
        <Check label="Audit chain intact" ok={result.audit_chain_intact} detail="No event in the trail was altered." fail="An event in the trail was altered." skipped={skipped} />
      </ul>
      {result.diff && (
        <div className="mt-8">
          <DiffView diff={result.diff} file={file} />
        </div>
      )}
      {!result.valid && !result.file_hash_matches && !result.diff && (
        <p className="mt-4 text-sm text-muted">
          We could not work out which signed file this came from, so we cannot show the exact changes. This usually means
          the hidden signature data was removed, or the file never came from SignSafe.
        </p>
      )}
    </div>
  );
}
