import type { Metadata } from "next";
import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import "./globals.css";


export const metadata: Metadata = {
  title: "SignSafe: sign documents with proof they were not changed",
  description: "A demo e-signature app with email OTP, a tamper-evident audit trail and a server seal.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Onest:wght@400;500;600;700&display=swap" />
      </head>
      <body className="flex min-h-screen flex-col overflow-x-hidden antialiased">
        <header className="border-b border-line bg-surface">
          <nav className="mx-auto flex max-w-5xl items-center justify-between px-5 py-3.5">
            <Link href="/" className="flex items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-ink text-[#cf8047]">
                <ShieldCheck className="h-5 w-5" aria-hidden />
              </span>
              <span className="text-xl font-semibold">SignSafe</span>
            </Link>
            <div className="flex items-center gap-2 text-sm">
              <Link href="/verify" className="rounded-md px-3 py-2 text-muted hover:text-ink">
                Verify a file
              </Link>
              <Link href="/new" className="btn btn-primary !py-2">
                Send a document
              </Link>
            </div>
          </nav>
        </header>
        <main className="mx-auto w-full max-w-5xl flex-1 px-5 py-10">{children}</main>
        <footer className="relative mt-10 overflow-hidden rounded-t-[2rem] bg-ink px-5 pb-32 pt-12 text-white">
          <p className="mx-auto max-w-5xl text-sm text-white/55">Demo only, not legally binding.</p>
          <p aria-hidden className="pointer-events-none absolute inset-x-0 -bottom-4 select-none text-center text-[19vw] font-bold leading-none text-white/5">
            SIGNSAFE
          </p>
        </footer>
      </body>
    </html>
  );
}
