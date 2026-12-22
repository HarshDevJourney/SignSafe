"use client";

import SignaturePadLib from "signature_pad";
import { Eraser, Undo2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

type Props = { onChange: (dataUrl: string | null) => void };

const SCRIPT_FONT = '"Snell Roundhand","Brush Script MT","Segoe Script","Apple Chancery",cursive';

export default function SignaturePad({ onChange }: Props) {
  const [mode, setMode] = useState<"draw" | "type">("draw");
  const [typed, setTyped] = useState("");
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const padRef = useRef<SignaturePadLib | null>(null);
  const emit = useRef(onChange);
  emit.current = onChange;

  // Draw mode
  useEffect(() => {
    if (mode !== "draw") return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ratio = Math.max(window.devicePixelRatio || 1, 1);
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * ratio;
    canvas.height = rect.height * ratio;
    canvas.getContext("2d")?.scale(ratio, ratio);

    const pad = new SignaturePadLib(canvas, { penColor: "#111827", minWidth: 0.8, maxWidth: 2.4 });
    padRef.current = pad;
    pad.addEventListener("endStroke", () => {
      emit.current(pad.isEmpty() ? null : pad.toDataURL("image/png"));
    });
    emit.current(null);
    return () => {
      pad.off();
      padRef.current = null;
    };
  }, [mode]);

  // Type mode: render the typed name to a transparent PNG
  useEffect(() => {
    if (mode !== "type") return;
    const text = typed.trim().slice(0, 40);
    if (!text) {
      emit.current(null);
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = 700;
    canvas.height = 180;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.fillStyle = "#111827";
    ctx.font = `italic 72px ${SCRIPT_FONT}`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 350, 90, 660);
    emit.current(canvas.toDataURL("image/png"));
  }, [typed, mode]);

  const clear = () => {
    padRef.current?.clear();
    emit.current(null);
  };

  const undo = () => {
    const pad = padRef.current;
    if (!pad) return;
    const data = pad.toData();
    data.pop();
    pad.fromData(data);
    emit.current(pad.isEmpty() ? null : pad.toDataURL("image/png"));
  };

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <div className="inline-flex rounded-md border border-line p-0.5 text-sm">
          {(["draw", "type"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={`rounded px-3 py-1.5 ${mode === m ? "bg-ink text-paper" : "text-muted"}`}
            >
              {m === "draw" ? "Draw" : "Type instead"}
            </button>
          ))}
        </div>
        {mode === "draw" && (
          <div className="flex gap-2">
            <button type="button" onClick={undo} className="btn btn-secondary !px-3 !py-1.5">
              <Undo2 className="h-4 w-4" aria-hidden /> Undo
            </button>
            <button type="button" onClick={clear} className="btn btn-secondary !px-3 !py-1.5">
              <Eraser className="h-4 w-4" aria-hidden /> Clear
            </button>
          </div>
        )}
      </div>

      {mode === "draw" ? (
        <canvas
          ref={canvasRef}
          aria-label="Signature drawing area"
          className="h-44 w-full touch-none rounded-lg border border-line bg-white"
        />
      ) : (
        <div>
          <input
            className="input"
            placeholder="Type your full name"
            value={typed}
            maxLength={40}
            onChange={(e) => setTyped(e.target.value)}
          />
          <div
            className="mt-3 flex h-44 items-center justify-center rounded-lg border border-line bg-white px-4 text-5xl text-gray-900"
            style={{ fontFamily: SCRIPT_FONT, fontStyle: "italic" }}
          >
            {typed || <span className="text-base not-italic text-gray-400" style={{ fontFamily: "inherit" }}>Preview</span>}
          </div>
        </div>
      )}
    </div>
  );
}
