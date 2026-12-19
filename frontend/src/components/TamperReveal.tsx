"use client";

import { useEffect, useRef, useState } from "react";

const W = 600, H = 780, R = 115, DECAY = 0.016;

/** One drawing routine for both copies, so they line up exactly. */
function drawDoc(c: CanvasRenderingContext2D, bad: boolean, font: string) {
  const text = (s: string, x: number, y: number, size: number, color = "#111", weight = 400) => {
    c.font = `${weight} ${size}px ${font}`;
    c.fillStyle = color;
    c.fillText(s, x, y);
  };
  c.fillStyle = bad ? "#fbe9e4" : "#ffffff";
  c.fillRect(0, 0, W, H);
  text("Service agreement", 48, 84, 38, "#111", 600);
  text("Between Northpeak and the undersigned", 48, 116, 17, "#8d8d8d");

  const field = (label: string, value: string, fake: string, y: number) => {
    text(label, 48, y, 16, "#8d8d8d");
    if (bad) {
      c.fillStyle = "#b42318";
      c.fillRect(40, y + 12, 520, 46);
    }
    text(bad ? fake : value, 48, y + 45, 30, bad ? "#fff" : "#111", 600);
  };
  field("Total fee", "$4,000", "$40,000", 172);
  field("Payment due", "Within 30 days", "Within 3 days", 268);
  field("Pay into account", "•••• 2214", "•••• 9087", 364);

  c.fillStyle = "#e3e2df";
  [500, 470, 510, 390].forEach((w, i) => c.fillRect(48, 468 + i * 28, w, 9));

  c.fillStyle = "#e6e5e2";
  c.fillRect(48, 680, 260, 2);
  c.font = `italic 46px "Segoe Script", "Brush Script MT", cursive`;
  c.fillStyle = "#111";
  c.fillText("A. Rivera", 60, 668);
  text("Signer", 48, 706, 15, "#8d8d8d");

  c.save();
  c.translate(455, 665);
  c.rotate(-0.16);
  c.strokeStyle = bad ? "#b42318" : "#0b6e5f";
  c.lineWidth = 4;
  c.strokeRect(-92, -32, 184, 64);
  c.textAlign = "center";
  text(bad ? "Tampered" : "Sealed", 0, 11, 32, c.strokeStyle as string, 700);
  c.restore();
}

export default function TamperReveal() {
  const base = useRef<HTMLCanvasElement>(null);
  const trail = useRef<HTMLCanvasElement>(null);
  const full = useRef(false);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    full.current = showAll;
  }, [showAll]);

  useEffect(() => {
    const b = base.current!.getContext("2d")!;
    const t = trail.current!.getContext("2d")!;
    const cover = document.createElement("canvas");
    cover.width = W;
    cover.height = H;
    const brush = document.createElement("canvas");
    brush.width = brush.height = R * 2;
    const bc = brush.getContext("2d")!;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

    const font = getComputedStyle(document.body).fontFamily;
    const paint = () => {
      drawDoc(b, false, font);
      drawDoc(cover.getContext("2d")!, true, font);
    };
    paint();
    document.fonts.ready.then(paint);

    let points: [number, number][] = [];
    let last: [number, number] | null = null;
    let idle = 0, raf = 0, frame = 0, touched = false;

    const move = (e: PointerEvent) => {
      const r = trail.current!.getBoundingClientRect();
      const x = ((e.clientX - r.left) * W) / r.width;
      const y = ((e.clientY - r.top) * H) / r.height;
      if (x < -R || y < -R || x > W + R || y > H + R) {
        last = null;
        return;
      }
      touched = true;
      const [px, py] = last ?? [x, y];
      const n = Math.max(1, Math.min(Math.ceil(Math.hypot(x - px, y - py) / (R * 0.3)), 60));
      for (let i = 1; i <= n; i++) points.push([px + ((x - px) * i) / n, py + ((y - py) * i) / n]);
      last = [x, y];
    };

    const stamp = ([x, y]: [number, number]) => {
      bc.globalCompositeOperation = "source-over";
      bc.clearRect(0, 0, R * 2, R * 2);
      const g = bc.createRadialGradient(R, R, 0, R, R, R);
      g.addColorStop(0, "rgba(0,0,0,1)");
      g.addColorStop(0.55, "rgba(0,0,0,.82)");
      g.addColorStop(1, "rgba(0,0,0,0)");
      bc.fillStyle = g;
      bc.fillRect(0, 0, R * 2, R * 2);
      bc.globalCompositeOperation = "source-in";
      bc.drawImage(cover, R - x, R - y);
      t.drawImage(brush, x - R, y - R);
    };

    const tick = () => {
      raf = requestAnimationFrame(tick);
      if (full.current) {
        t.globalCompositeOperation = "source-over";
        t.drawImage(cover, 0, 0);
        idle = 0;
        return;
      }
      // One sweep on load shows touch users what the page does.
      frame++;
      if (!touched && !still && frame < 110) points.push([80 + frame * 4, 230 + Math.sin(frame / 14) * 80]);
      idle = points.length ? 0 : idle + 1;
      if (idle > 120) {
        t.clearRect(0, 0, W, H);
        return;
      }
      t.globalCompositeOperation = "destination-out";
      t.fillStyle = `rgba(0,0,0,${points.length ? DECAY : Math.min(DECAY + idle * 0.004, 0.5)})`;
      t.fillRect(0, 0, W, H);
      t.globalCompositeOperation = "source-over";
      points.forEach(stamp);
      points = [];
    };

    addEventListener("pointermove", move);
    tick();
    return () => {
      removeEventListener("pointermove", move);
      cancelAnimationFrame(raf);
    };
  }, []);

  return (
    <figure className="mx-auto w-full max-w-md">
      <div className="relative touch-pan-y overflow-hidden rounded-[2rem] bg-white shadow-2xl">
        <canvas
          ref={base} width={W} height={H} className="block h-auto w-full" role="img"
          aria-label="Example signed agreement. The tampered copy changes the fee, due date and account number."
        />
        <canvas ref={trail} width={W} height={H} className="pointer-events-none absolute inset-0 h-full w-full" aria-hidden />
      </div>
      <figcaption className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm text-[#111]/70">
        <span>Move over the page to see an edited copy. Example only.</span>
        <button type="button" className="btn btn-secondary" aria-pressed={showAll} onClick={() => setShowAll((v) => !v)}>
          {showAll ? "Show original" : "Show edited copy"}
        </button>
      </figcaption>
    </figure>
  );
}
