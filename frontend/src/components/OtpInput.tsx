"use client";

import { useEffect, useRef } from "react";

type Props = { value: string; onChange: (value: string) => void; disabled?: boolean };

export default function OtpInput({ value, onChange, disabled }: Props) {
  const refs = useRef<(HTMLInputElement | null)[]>([]);

  useEffect(() => {
    if (!disabled) refs.current[0]?.focus();
  }, [disabled]);

  const focus = (i: number) => refs.current[Math.min(Math.max(i, 0), 5)]?.focus();

  return (
    <div className="flex gap-2" role="group" aria-label="6-digit code">
      {Array.from({ length: 6 }, (_, i) => (
        <input
          key={i}
          ref={(el) => {
            refs.current[i] = el;
          }}
          value={value[i] ?? ""}
          disabled={disabled}
          inputMode="numeric"
          autoComplete={i === 0 ? "one-time-code" : "off"}
          aria-label={`Digit ${i + 1}`}
          maxLength={6}
          onChange={(e) => {
            const digits = e.target.value.replace(/\D/g, "");
            if (!digits) return;
            const next = (value.slice(0, i) + digits).slice(0, 6);
            onChange(next);
            focus(next.length);
          }}
          onKeyDown={(e) => {
            if (e.key === "Backspace") {
              e.preventDefault();
              const keep = value[i] ? i : i - 1;
              onChange(value.slice(0, Math.max(keep, 0)));
              focus(keep);
            }
          }}
          onPaste={(e) => {
            const digits = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6);
            if (digits) {
              e.preventDefault();
              onChange(digits);
              focus(digits.length);
            }
          }}
          className="h-12 w-11 rounded-md border border-line bg-surface text-center font-mono text-xl disabled:opacity-40"
        />
      ))}
    </div>
  );
}
