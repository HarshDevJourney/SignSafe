import { Check } from "lucide-react";

export default function StepIndicator({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="flex items-center gap-2 text-sm" aria-label="Progress">
      {steps.map((label, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <li
            key={label}
            aria-current={active ? "step" : undefined}
            className={`flex items-center gap-2 rounded-full border px-3 py-1.5 ${
              active ? "border-ink bg-ink text-paper" : done ? "border-seal bg-seal-soft text-seal" : "border-line text-muted"
            }`}
          >
            {done ? <Check className="h-3.5 w-3.5" aria-hidden /> : <span className="font-medium">{i + 1}</span>}
            <span className="hidden sm:inline">{label}</span>
          </li>
        );
      })}
    </ol>
  );
}
