import { useEffect, useRef } from "react";
import { still } from "./motion";

const COUNT = 100;
const REACH = 110;
const AWAY = -9999;

/**
 * The network behind the page, from elsayed.engineer: it backs away from the cursor, reaches for it with cyan lines,
 * and regroups as you scroll. Scattered at the top, three teams around the agents, a grid for the evidence, one
 * cluster for the report.
 */
export function Backdrop() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    let w = 0;
    let h = 0;
    let zone = 0;
    let dim = 0;
    let mx = AWAY;
    let my = AWAY;
    let frame = 0;
    let layouts: [number, number][][] = [];
    const nodes = Array.from({ length: COUNT }, () => ({
      x: Math.random() * window.innerWidth,
      y: Math.random() * window.innerHeight,
      phase: Math.random() * 6.283,
      speed: 0.5 + Math.random() * 0.8,
    }));

    const arrange = () => {
      const each = (f: (i: number) => [number, number]) => Array.from({ length: COUNT }, (_, i) => f(i));
      const cols = Math.ceil(Math.sqrt((COUNT * w) / h));
      const rows = Math.ceil(COUNT / cols);
      const least = Math.min(w, h);
      const teams = [[w * 0.1, h * 0.3], [w * 0.5, h * 0.92], [w * 0.9, h * 0.3]];
      layouts = [
        each(() => [Math.random() * w, Math.random() * h]),
        each((i) => {
          const a = Math.random() * 6.283;
          const r = 20 + Math.random() * least * 0.16;
          return [teams[i % 3][0] + Math.cos(a) * r, teams[i % 3][1] + Math.sin(a) * r];
        }),
        each((i) => [
          (w / (cols + 1)) * ((i % cols) + 1) + (Math.random() - 0.5) * 8,
          (h / (rows + 1)) * (Math.floor(i / cols) + 1) + (Math.random() - 0.5) * 8,
        ]),
        each(() => {
          const a = Math.random() * 6.283;
          const r = 10 + Math.random() * least * 0.34;
          return [w / 2 + Math.cos(a) * r * 1.6, h * 0.45 + Math.sin(a) * r];
        }),
      ];
    };
    const draw = (t: number, settle: boolean) => {
      ctx.clearRect(0, 0, w, h);
      const alpha = 1 - dim;
      nodes.forEach((n, i) => {
        const [hx, hy] = layouts[zone][i];
        const tx = hx + Math.sin(t * 0.001 * n.speed + n.phase) * 7;
        const ty = hy + Math.cos(t * 0.0012 * n.speed + n.phase) * 7;
        const pull = settle ? 1 : 0.045;
        n.x += (tx - n.x) * pull;
        n.y += (ty - n.y) * pull;
        const d = Math.hypot(n.x - mx, n.y - my);
        if (d < 120 && d > 0.1) {
          n.x += ((n.x - mx) / d) * 1.6;
          n.y += ((n.y - my) / d) * 1.6;
        }
      });
      const line = (x1: number, y1: number, x2: number, y2: number, colour: string, width: number) => {
        ctx.strokeStyle = colour;
        ctx.lineWidth = width;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
      };
      nodes.forEach((a, i) => {
        for (let j = i + 1; j < COUNT; j++) {
          const b = nodes[j];
          const d = Math.hypot(a.x - b.x, a.y - b.y);
          if (d < REACH) line(a.x, a.y, b.x, b.y, `rgba(139,127,245,${(1 - d / REACH) * 0.32 * alpha})`, 1);
        }
      });
      for (const n of nodes) {
        const d = Math.hypot(n.x - mx, n.y - my);
        const near = d < 160;
        if (near) line(mx, my, n.x, n.y, `rgba(57,214,224,${0.55 * (1 - d / 160) * alpha})`, 1.2);
        ctx.fillStyle = near ? `rgba(57,214,224,${0.95 * alpha})` : `rgba(83,74,183,${0.8 * alpha})`;
        ctx.beginPath();
        ctx.arc(n.x, n.y, near ? 2.4 : 1.9, 0, 7);
        ctx.fill();
      }
    };
    const size = () => {
      // Phones resize the window whenever the address bar hides: only rebuild for a real change.
      if (window.innerWidth === w && window.innerHeight <= h) return;
      const ratio = Math.min(window.devicePixelRatio, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * ratio;
      canvas.height = h * ratio;
      canvas.style.height = `${h}px`;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      arrange();
      if (still()) draw(0, true);
    };
    const move = (e: PointerEvent) => {
      if (e.pointerType === "touch") return;
      mx = e.clientX;
      my = e.clientY;
    };
    const leave = () => {
      mx = my = AWAY;
    };
    const scroll = () => {
      const anchor = window.innerHeight * 0.5;
      const passed = (id: string) => (document.getElementById(id)?.getBoundingClientRect().top ?? 1e9) <= anchor;
      zone = passed("report") ? 3 : passed("evidence") ? 2 : passed("team") ? 1 : 0;
      dim = Math.min(0.45, (window.scrollY / window.innerHeight) * 0.45);
    };

    size();
    window.addEventListener("resize", size);
    if (!still()) {
      const tick = (t: number) => {
        draw(t, false);
        frame = requestAnimationFrame(tick);
      };
      frame = requestAnimationFrame(tick);
      scroll();
      window.addEventListener("pointermove", move);
      document.documentElement.addEventListener("mouseleave", leave);
      window.addEventListener("scroll", scroll, { passive: true });
    }
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", size);
      window.removeEventListener("pointermove", move);
      document.documentElement.removeEventListener("mouseleave", leave);
      window.removeEventListener("scroll", scroll);
    };
  }, []);
  return (
    <>
      <canvas ref={ref} className="backdrop" aria-hidden="true" />
      <div className="scanline" aria-hidden="true" />
    </>
  );
}

/** The dot and trailing ring that replace the pointer, for a mouse only. */
export function Cursor() {
  const dot = useRef<HTMLDivElement>(null);
  const ring = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!window.matchMedia("(pointer: fine)").matches || still()) return;
    const root = document.documentElement;
    let [x, y, rx, ry] = [-100, -100, -100, -100];
    let frame = 0;
    const put = (el: HTMLElement, px: number, py: number) => (el.style.transform = `translate(${px}px, ${py}px)`);
    const move = (e: PointerEvent) => {
      if (e.pointerType === "touch") return;
      if (x < 0) [rx, ry] = [e.clientX, e.clientY];
      [x, y] = [e.clientX, e.clientY];
      put(dot.current!, x, y);
      root.classList.add("own-cursor"); // the system pointer goes only once ours is in place
    };
    const over = (e: MouseEvent) => {
      const el = e.target as Element;
      ring.current!.classList.toggle("hovering", Boolean(el.closest("a,button,input,select,summary,.lane,.ideas > div,.token")));
      const typing = Boolean(el.closest('input:not([type="range"])'));
      dot.current!.hidden = ring.current!.hidden = typing;
    };
    const press = () => ring.current!.classList.add("pressed");
    const release = () => ring.current!.classList.remove("pressed");
    const leave = () => {
      x = y = rx = ry = -100;
      put(dot.current!, x, y);
    };
    const follow = () => {
      rx += (x - rx) * 0.18;
      ry += (y - ry) * 0.18;
      put(ring.current!, rx, ry);
      frame = requestAnimationFrame(follow);
    };
    frame = requestAnimationFrame(follow);
    window.addEventListener("pointermove", move);
    window.addEventListener("mouseover", over);
    window.addEventListener("pointerdown", press);
    window.addEventListener("pointerup", release);
    root.addEventListener("mouseleave", leave);
    return () => {
      cancelAnimationFrame(frame);
      root.classList.remove("own-cursor");
      window.removeEventListener("pointermove", move);
      window.removeEventListener("mouseover", over);
      window.removeEventListener("pointerdown", press);
      window.removeEventListener("pointerup", release);
      root.removeEventListener("mouseleave", leave);
    };
  }, []);
  return (
    <>
      <div ref={ring} className="cursor-ring" aria-hidden="true"><i /></div>
      <div ref={dot} className="cursor-dot" aria-hidden="true"><i /></div>
    </>
  );
}

const WORDS: [string, string, string][] = [
  ["Cross", "#e9e9f2", "#9aa0b5"],
  ["check", "#8b7ff5", "#cecbf6"],
];

/** The name set in dots on springs: they fly in, scatter from the cursor or a finger, and find their way home. */
export function DotTitle() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d")!;
    type Dot = { x: number; y: number; vx: number; vy: number; hx: number; hy: number; home: string; out: string };
    let dots: Dot[] = [];
    let w = 0;
    let h = 0;
    let step = 4;
    let mx = AWAY;
    let my = AWAY;
    let frame = 0;
    let gone = false;
    const quiet = still();

    const paint = () => {
      ctx.clearRect(0, 0, w, h);
      for (const p of dots) {
        ctx.fillStyle = Math.hypot(p.x - p.hx, p.y - p.hy) > 6 ? p.out : p.home;
        ctx.beginPath();
        ctx.arc(p.x, p.y, step * 0.36, 0, 7);
        ctx.fill();
      }
    };
    const build = () => {
      const ruler = document.createElement("canvas").getContext("2d")!;
      ruler.font = '700 100px "Space Grotesk", sans-serif';
      w = Math.floor(Math.min(canvas.parentElement!.clientWidth, 760));
      const size = (98 * w) / ruler.measureText("Crosscheck").width;
      h = Math.round(size * 1.02);
      step = Math.max(3, size / 26);
      const probe = document.createElement("canvas");
      probe.width = w;
      probe.height = h;
      const p = probe.getContext("2d", { willReadFrequently: true })!;
      p.font = `700 ${size}px "Space Grotesk", sans-serif`;
      const old = dots;
      dots = [];
      let left = 0;
      for (const [word, home, out] of WORDS) {
        p.clearRect(0, 0, w, h);
        p.fillText(word, left, size * 0.8);
        left += p.measureText(word).width;
        const { data } = p.getImageData(0, 0, w, h);
        for (let y = step / 2; y < h; y += step) {
          for (let x = step / 2; x < w; x += step) {
            if (data[(Math.floor(y) * w + Math.floor(x)) * 4 + 3] < 128) continue;
            const was = old[dots.length];
            dots.push({
              x: quiet ? x : (was?.x ?? w / 2 + (Math.random() - 0.5) * w * 2.4),
              y: quiet ? y : (was?.y ?? h / 2 + (Math.random() - 0.5) * 1200),
              vx: 0, vy: 0, hx: x, hy: y, home, out,
            });
          }
        }
      }
      const ratio = Math.min(window.devicePixelRatio, 2);
      canvas.width = w * ratio;
      canvas.height = h * ratio;
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      if (quiet) paint();
    };
    const tick = () => {
      if (canvas.getBoundingClientRect().bottom > 0) {
        for (const p of dots) {
          const dx = p.x - mx;
          const dy = p.y - my;
          const d = Math.hypot(dx, dy);
          if (d < 60 && d > 0.1) {
            p.vx += (dx / d) * 2.6;
            p.vy += (dy / d) * 2.6;
          }
          p.vx = (p.vx + (p.hx - p.x) * 0.04) * 0.87;
          p.vy = (p.vy + (p.hy - p.y) * 0.04) * 0.87;
          p.x += p.vx;
          p.y += p.vy;
        }
        paint();
      }
      frame = requestAnimationFrame(tick);
    };
    const reach = (x: number, y: number) => {
      const box = canvas.getBoundingClientRect();
      [mx, my] = [x - box.left, y - box.top];
    };
    const move = (e: PointerEvent) => e.pointerType !== "touch" && reach(e.clientX, e.clientY);
    const touch = (e: TouchEvent) => reach(e.touches[0].clientX, e.touches[0].clientY);
    const away = () => {
      mx = my = AWAY;
    };
    document.fonts
      .load('700 40px "Space Grotesk"')
      .catch(() => [])
      .then(() => {
        if (gone) return;
        build();
        if (!quiet) frame = requestAnimationFrame(tick);
      });
    let last = window.innerWidth;
    const resize = () => {
      if (window.innerWidth === last) return;
      last = window.innerWidth;
      build();
    };
    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", move);
    window.addEventListener("touchmove", touch, { passive: true });
    window.addEventListener("touchend", away);
    document.documentElement.addEventListener("mouseleave", away);
    return () => {
      gone = true;
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("touchmove", touch);
      window.removeEventListener("touchend", away);
      document.documentElement.removeEventListener("mouseleave", away);
    };
  }, []);
  return (
    <h1>
      <span className="sr-only">Crosscheck</span>
      <canvas ref={ref} aria-hidden="true" />
    </h1>
  );
}
