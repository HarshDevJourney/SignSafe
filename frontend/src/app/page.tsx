import Link from "next/link";
import { ArrowRight } from "lucide-react";
import TamperReveal from "@/components/TamperReveal";

const STEPS = [
  ["Upload", "Add a PDF or an image and the signer’s email. You get a one-time signing link."],
  ["Confirm", "The signer proves they own the email with a 6-digit code."],
  ["Sign", "They draw or type a signature. It is stored invisibly inside the file."],
  ["Check", "Upload the signed file to verify it. A single changed byte fails."],
];
const bleed = "relative left-1/2 w-screen -translate-x-1/2";

export default function Home() {
  return (
    <div className="-mt-10 space-y-16">
      <section className={`${bleed} overflow-hidden rounded-b-[2rem] bg-gradient-to-b from-[#ecebe9] to-[#c9c9c9]`}>
        <p aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 select-none text-center text-[19vw] font-bold leading-none text-white/40">
          SIGNSAFE
        </p>
        <div className="relative mx-auto grid max-w-6xl items-center gap-12 px-5 py-16 lg:grid-cols-[1.2fr_1fr] lg:py-24">
          <div className="text-[#111]">
            <h1 className="text-5xl font-semibold leading-[.98] tracking-tight sm:text-7xl">
              Sign it once.<br />Catch every change.
            </h1>
            <p className="mt-6 max-w-md text-lg text-[#111]/70">
              The signature is hidden inside the file and the file is sealed. Anyone can check whether it was tampered with.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/new" className="btn btn-primary">Send a document <ArrowRight className="h-4 w-4" aria-hidden /></Link>
              <Link href="/verify" className="btn btn-secondary">Verify a file</Link>
            </div>
          </div>
          <TamperReveal />
        </div>
      </section>

      <ul aria-label="Upload, sign, then verify" className="grid gap-3 sm:grid-cols-4">
        {[["Upload", "bg-[#f1f0ee] text-[#111]"], ["Sign", "bg-gradient-to-br from-[#cf8047] to-[#97501f] text-white"], ["→", "bg-ink text-white"], ["Verify", "bg-[#f1f0ee] text-muted"]].map(([word, cls]) => (
          <li key={word} className={`grid h-24 place-items-center rounded-full text-3xl font-medium transition-transform hover:scale-[1.03] sm:h-36 ${cls}`}>{word}</li>
        ))}
      </ul>

      <section className="rounded-[2rem] bg-ink px-6 py-12 text-white sm:px-12">
        <h2 className="text-3xl font-medium tracking-tight">How it works</h2>
        <ol className="mt-10 grid gap-10 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(([title, body], i) => (
            <li key={title}>
              <span className="text-5xl font-semibold text-[#cf8047]">{i + 1}</span>
              <h3 className="mt-3 text-xl font-medium">{title}</h3>
              <p className="mt-2 text-sm text-white/55">{body}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
