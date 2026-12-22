"use client";

import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import OtpInput from "@/components/OtpInput";
import PdfViewer from "@/components/PdfViewer";
import SignaturePad from "@/components/SignaturePad";
import StepIndicator from "@/components/StepIndicator";
import { api, ApiError, MAILPIT_URL } from "@/lib/api";
import type { LinkInfo } from "@/lib/types";

const FATAL: Record<string, { title: string; body: string }> = {
  link_invalid: { title: "This link is not valid", body: "Check that you copied the whole link, or ask the sender for a new one." },
  link_expired: { title: "This link has expired", body: "Signing links last 48 hours. Ask the sender to create a new one." },
  link_used: { title: "Already signed", body: "This document has been signed and the link can no longer be used." },
};

export default function SignPage() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();

  const [info, setInfo] = useState<LinkInfo | null>(null);
  const [fatal, setFatal] = useState<ApiError | null>(null);
  const [step, setStep] = useState(0);

  const [codeSent, setCodeSent] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [code, setCode] = useState("");
  const [otpError, setOtpError] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [session, setSession] = useState<string | null>(null); // kept in memory, never localStorage

  const [signature, setSignature] = useState<string | null>(null);
  const [signError, setSignError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loaded = useRef(false);
  useEffect(() => {
    if (loaded.current) return;
    loaded.current = true;
    api.getLink(token).then(setInfo).catch((e) => setFatal(e instanceof ApiError ? e : new ApiError(0, "network", "Something went wrong.")));
  }, [token]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  const sendCode = async () => {
    setBusy(true);
    setOtpError(null);
    setCode("");
    try {
      await api.requestOtp(token);
      setCodeSent(true);
      setCooldown(30);
    } catch (e) {
      if (e instanceof ApiError) {
        if (e.code === "otp_locked") setLocked(true);
        setOtpError(e.message);
      } else setOtpError("Could not send the code.");
    } finally {
      setBusy(false);
    }
  };

  const verifyCode = async () => {
    setBusy(true);
    setOtpError(null);
    try {
      const res = await api.verifyOtp(token, code);
      setSession(res.session_token);
      setStep(2);
    } catch (e) {
      setCode("");
      if (e instanceof ApiError) {
        if (e.code === "otp_locked") setLocked(true);
        const left = typeof e.extra.attempts_left === "number" ? e.extra.attempts_left : null;
        setOtpError(left !== null ? `${e.message} ${left} ${left === 1 ? "attempt" : "attempts"} left.` : e.message);
      } else setOtpError("Could not verify the code.");
    } finally {
      setBusy(false);
    }
  };

  const sign = async () => {
    if (!session || !signature) return;
    setBusy(true);
    setSignError(null);
    try {
      const res = await api.submit(token, session, signature);
      router.push(`/done/${res.document_id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "otp_required") {
        setSession(null);
        setStep(1);
        setCodeSent(false);
        setOtpError("Your verification expired. Request a new code.");
      } else setSignError(e instanceof ApiError ? e.message : "Signing failed.");
      setBusy(false);
    }
  };

  if (fatal) {
    const copy = FATAL[fatal.code] ?? { title: "Something went wrong", body: fatal.message };
    return (
      <div className="card mx-auto max-w-lg">
        <h1 className="font-serif text-2xl font-semibold">{copy.title}</h1>
        <p className="mt-2 text-muted">{copy.body}</p>
        {fatal.code === "link_used" && (
          <Link href="/verify" className="btn btn-secondary mt-4">Verify the signed file</Link>
        )}
      </div>
    );
  }
  if (!info) return <div className="h-40 animate-pulse rounded-lg bg-line" aria-label="Loading" />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="truncate font-serif text-3xl font-semibold">{info.filename}</h1>
          <p className="mt-1 text-sm text-muted">
            For {info.signer_email}. Link expires {new Date(info.expires_at).toLocaleString()}.
          </p>
        </div>
        <StepIndicator steps={["Review", "Verify identity", "Sign"]} current={step} />
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        {info.is_image ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={api.pdfUrl(token)} alt={`Preview of ${info.filename}`} className="w-full self-start rounded-xl border border-line bg-surface shadow-sm" />
        ) : (
          <PdfViewer src={api.pdfUrl(token)} title={`Preview of ${info.filename}`} />
        )}

        <aside className="card space-y-5 self-start shadow-sm lg:sticky lg:top-6">
          {step === 0 && (
            <>
              <h2 className="font-serif text-2xl font-semibold">Review the document</h2>
              <p className="text-muted">
                Read the document on the left. When you are ready, confirm your email and add your signature.
              </p>
              <button type="button" className="btn btn-primary w-full" onClick={() => setStep(1)}>
                Continue to verification
              </button>
            </>
          )}

          {step === 1 && (
            <>
              <h2 className="font-serif text-2xl font-semibold">Confirm it is you</h2>
              {!codeSent ? (
                <>
                  <p className="text-muted">We will email a 6-digit code to {info.signer_email}.</p>
                  <button type="button" className="btn btn-primary w-full" onClick={sendCode} disabled={busy || locked}>
                    {busy ? "Sending…" : "Send code"}
                  </button>
                </>
              ) : (
                <>
                  <p className="text-muted">
                    Enter the code sent to {info.signer_email}. Demo: read it in{" "}
                    <a href={MAILPIT_URL} target="_blank" rel="noreferrer" className="underline">Mailpit</a>.
                  </p>
                  <OtpInput value={code} onChange={setCode} disabled={busy || locked} />
                  <div className="flex flex-wrap gap-3">
                    <button type="button" className="btn btn-primary" onClick={verifyCode} disabled={code.length !== 6 || busy || locked}>
                      {busy ? "Checking…" : "Verify code"}
                    </button>
                    <button type="button" className="btn btn-secondary" onClick={sendCode} disabled={cooldown > 0 || busy || locked}>
                      {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend code"}
                    </button>
                  </div>
                </>
              )}
              {otpError && (
                <p role="alert" className="rounded-md bg-alarm-soft px-3 py-2 text-sm text-alarm">{otpError}</p>
              )}
              {locked && (
                <p className="text-sm text-muted">
                  This request is locked. Ask the sender for a new link, or try again in 15 minutes.
                </p>
              )}
            </>
          )}

          {step === 2 && (
            <>
              <h2 className="font-serif text-2xl font-semibold">Add your signature</h2>
              <SignaturePad onChange={setSignature} />
              {signError && (
                <p role="alert" className="rounded-md bg-alarm-soft px-3 py-2 text-sm text-alarm">{signError}</p>
              )}
              <button type="button" className="btn btn-primary w-full" onClick={sign} disabled={!signature || busy}>
                {busy ? "Signing…" : "Sign document"}
              </button>
              <p className="text-sm text-muted">
                Your signature is kept inside the file&rsquo;s hidden data.{" "}
                {info.is_image ? "The image looks the same and keeps its format." : "One last page with a verification QR code is added."}
              </p>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}
