import { useEffect, useRef, useState } from "react";
import { noise, still } from "./motion";

/** Text that resolves out of noise the first time it is seen. Screen readers get the plain words at once. */
export function Decode({ children }: { children: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.textContent = children;
    if (still()) return;
    let frame = 0;
    const seen = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        seen.disconnect();
        const start = performance.now();
        const step = (now: number) => {
          const known = Math.floor((children.length * (now - start)) / 800);
          el.textContent = [...children].map((c, i) => (c === " " || i < known ? c : noise())).join("");
          if (known < children.length) frame = requestAnimationFrame(step);
        };
        frame = requestAnimationFrame(step);
      },
      { threshold: 0.3 },
    );
    seen.observe(el);
    return () => {
      seen.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [children]);
  return (
    <>
      <span className="sr-only">{children}</span>
      <span ref={ref} aria-hidden="true" />
    </>
  );
}

/** Lines typed and erased in turn, like a prompt being tried out. Decorative. */
export function Typed({ lines }: { lines: string[] }) {
  const [text, setText] = useState(() => (still() ? lines[0] : ""));
  useEffect(() => {
    if (still()) return;
    let [line, at, erasing] = [0, 0, false];
    let timer = 0;
    const tick = () => {
      at = erasing ? Math.max(at - 3, 0) : at + 1;
      setText(lines[line].slice(0, at));
      let wait = erasing ? 16 : 42;
      if (!erasing && at === lines[line].length) [erasing, wait] = [true, 2100];
      else if (erasing && at === 0) [erasing, line, wait] = [false, (line + 1) % lines.length, 300];
      timer = window.setTimeout(tick, wait);
    };
    timer = window.setTimeout(tick, 900);
    return () => clearTimeout(timer);
  }, [lines]);
  return (
    <p className="typed" aria-hidden="true">
      {text}
      <i className="caret" />
    </p>
  );
}

/** A tag that glitches now and then. */
export function Glitch({ children }: { children: string }) {
  const ref = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (still()) return;
    const [red, blue] = ref.current!.querySelectorAll<HTMLElement>("span");
    let burst = 0;
    const jitter = () => `${(Math.random() * 7 - 3.5).toFixed(1)}px`;
    const every = window.setInterval(() => {
      let n = 0;
      clearInterval(burst);
      burst = window.setInterval(() => {
        const cut = Math.random() * 60;
        for (const [el, top] of [[red, cut], [blue, 60 - cut]] as const) {
          el.style.opacity = "0.9";
          el.style.transform = `translate(${jitter()}, ${jitter()})`;
          el.style.clipPath = `inset(${top}% 0 ${Math.max(60 - top, 5)}% 0)`;
        }
        if (++n > 8) {
          clearInterval(burst);
          red.style.opacity = blue.style.opacity = "0";
        }
      }, 42);
    }, 4200);
    return () => {
      clearInterval(every);
      clearInterval(burst);
    };
  }, []);
  return (
    <p className="pre" ref={ref}>
      <span className="ga" aria-hidden="true">{children}</span>
      <span className="gb" aria-hidden="true">{children}</span>
      {children}
    </p>
  );
}

/** The bar along the top and the prompt that types `cd` as you move between sections. */
export function Prompt({ sections }: { sections: string[] }) {
  const bar = useRef<HTMLDivElement>(null);
  const [path, setPath] = useState("");
  const [command, setCommand] = useState("");
  useEffect(() => {
    let shown = "";
    let typing = 0;
    let timer = 0;
    const current = () =>
      [...sections].reverse().find((id) => {
        const el = document.getElementById(id);
        return el && el.getBoundingClientRect().top < window.innerHeight * 0.55;
      }) ?? "";
    const check = () => {
      const want = current();
      if (want === shown || typing) return;
      const text = want ? `cd ${want}` : "cd ..";
      let at = still() ? text.length : 0;
      const type = () => {
        at += 1;
        setCommand(text.slice(0, at));
        if (at < text.length) {
          typing = window.setTimeout(type, 38);
          return;
        }
        typing = window.setTimeout(() => {
          setPath(want && `/${want}`);
          setCommand("");
          shown = want;
          typing = 0;
        }, still() ? 0 : 300);
      };
      type();
    };
    timer = window.setInterval(check, 350);
    const scroll = () => {
      const max = document.documentElement.scrollHeight - window.innerHeight;
      bar.current!.style.scale = `${max > 0 ? window.scrollY / max : 0} 1`;
    };
    window.addEventListener("scroll", scroll, { passive: true });
    return () => {
      clearInterval(timer);
      clearTimeout(typing);
      window.removeEventListener("scroll", scroll);
    };
  }, [sections]);
  return (
    <>
      <div className="progress" ref={bar} aria-hidden="true" />
      <a className="prompt" href="https://elsayed.engineer/" aria-label="mahmoud@ai, back to elsayed.engineer">
        mahmoud@ai:<b>~/crosscheck{path}</b>$ <em>{command}</em>
        <i className="caret" />
      </a>
    </>
  );
}
