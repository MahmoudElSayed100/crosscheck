import { useEffect, useRef } from "react";

const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The drifting constellation behind the page. Decorative: one still frame if motion is unwelcome. */
export function Backdrop() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    let w = 0;
    let h = 0;
    let frame = 0;
    let dots: { x: number; y: number; vx: number; vy: number }[] = [];

    const draw = () => {
      ctx.clearRect(0, 0, w, h);
      ctx.lineWidth = 1;
      for (let i = 0; i < dots.length; i++) {
        const a = dots[i];
        for (let j = i + 1; j < dots.length; j++) {
          const b = dots[j];
          const d = Math.hypot(a.x - b.x, a.y - b.y);
          if (d > 130) continue;
          ctx.strokeStyle = `rgba(139,127,245,${0.22 * (1 - d / 130)})`;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(b.x, b.y);
          ctx.stroke();
        }
        ctx.fillStyle = "rgba(110,98,220,.7)";
        ctx.beginPath();
        ctx.arc(a.x, a.y, 1.7, 0, 7);
        ctx.fill();
      }
    };
    const tick = () => {
      for (const d of dots) {
        d.x = (d.x + d.vx + w) % w;
        d.y = (d.y + d.vy + h) % h;
      }
      draw();
      frame = requestAnimationFrame(tick);
    };
    const size = () => {
      // Phones resize the window whenever the address bar hides: keep the dots unless the width changes.
      if (window.innerWidth === w && window.innerHeight <= h) return;
      const ratio = Math.min(window.devicePixelRatio, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * ratio;
      canvas.height = h * ratio;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      dots = Array.from({ length: Math.min(90, Math.round((w * h) / 13000)) }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.25,
        vy: (Math.random() - 0.5) * 0.25,
      }));
      draw();
    };
    size();
    if (!still()) frame = requestAnimationFrame(tick);
    window.addEventListener("resize", size);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", size);
    };
  }, []);
  return <canvas ref={ref} className="backdrop" aria-hidden="true" />;
}

const WORDS: [string, string][] = [
  ["Cross", "#e9e9f2"],
  ["check", "#8b7ff5"],
];

/** The name set in dots, which fly into place once. */
export function DotTitle() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    let frame = 0;
    let gone = false;

    const build = (animate: boolean) => {
      cancelAnimationFrame(frame);
      const width = Math.min(canvas.parentElement!.clientWidth, 760);
      const ruler = document.createElement("canvas").getContext("2d")!;
      ruler.font = '700 100px "Space Grotesk", sans-serif';
      const size = (98 * width) / ruler.measureText("Crosscheck").width;
      const height = Math.round(size * 1.02);
      const ratio = Math.min(window.devicePixelRatio, 2);
      const step = Math.max(3, size / 26);

      const probe = document.createElement("canvas");
      probe.width = width;
      probe.height = height;
      const p = probe.getContext("2d", { willReadFrequently: true })!;
      p.font = `700 ${size}px "Space Grotesk", sans-serif`;
      p.textBaseline = "alphabetic";
      const dots: { x: number; y: number; fx: number; fy: number; wait: number; colour: string }[] = [];
      let left = 0;
      for (const [word, colour] of WORDS) {
        p.clearRect(0, 0, width, height);
        p.fillText(word, left, size * 0.8);
        left += p.measureText(word).width;
        const { data } = p.getImageData(0, 0, width, height);
        for (let y = step / 2; y < height; y += step) {
          for (let x = step / 2; x < width; x += step) {
            if (data[(Math.floor(y) * width + Math.floor(x)) * 4 + 3] < 128) continue;
            const turn = Math.random() * Math.PI * 2;
            const far = 60 + Math.random() * 160;
            dots.push({ x, y, fx: x + Math.cos(turn) * far, fy: y + Math.sin(turn) * far, wait: (x / width) * 0.45, colour });
          }
        }
      }

      canvas.width = width * ratio;
      canvas.height = height * ratio;
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      const ctx = canvas.getContext("2d")!;
      ctx.scale(ratio, ratio);
      const paint = (t: number) => {
        ctx.clearRect(0, 0, width, height);
        for (const d of dots) {
          const share = Math.min(Math.max((t - d.wait) / 0.55, 0), 1);
          const ease = 1 - (1 - share) ** 3;
          ctx.globalAlpha = ease;
          ctx.fillStyle = d.colour;
          ctx.beginPath();
          ctx.arc(d.fx + (d.x - d.fx) * ease, d.fy + (d.y - d.fy) * ease, step * 0.36, 0, 7);
          ctx.fill();
        }
      };
      if (!animate || still()) return paint(1);
      const start = performance.now();
      const tick = (now: number) => {
        const t = (now - start) / 1300;
        paint(Math.min(t, 1));
        if (t < 1) frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
    };

    document.fonts
      .load('700 40px "Space Grotesk"')
      .catch(() => [])
      .then(() => !gone && build(true));
    let last = window.innerWidth;
    const resize = () => {
      if (window.innerWidth === last) return;
      last = window.innerWidth;
      build(false);
    };
    window.addEventListener("resize", resize);
    return () => {
      gone = true;
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
    };
  }, []);
  return (
    <h1>
      <span className="sr-only">Crosscheck</span>
      <canvas ref={ref} aria-hidden="true" />
    </h1>
  );
}
