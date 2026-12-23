import Lenis from "lenis";

export const still = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

let lenis: Lenis | null = null;

/** Eased wheel scrolling, as on elsayed.engineer. Left to the browser when motion is unwelcome. */
export function smoothWheel() {
  if (still()) return () => {};
  const own = new Lenis({ duration: 1.15, easing: (t) => Math.min(1, 1.001 - 2 ** (-10 * t)), autoRaf: true });
  lenis = own;
  return () => {
    own.destroy();
    if (lenis === own) lenis = null;
  };
}

/** Scroll to an element, clear of the sticky bar or centred. */
export function glide(el: Element | null | undefined, centred = false) {
  if (!el) return;
  const box = el.getBoundingClientRect();
  const offset = centred ? -Math.max(70, (window.innerHeight - box.height) / 2) : -70;
  const top = window.scrollY + box.top + offset;
  if (lenis) lenis.scrollTo(top);
  else window.scrollTo({ top });
}

const NOISE = "!<>-_/[]{}=+*^?#";
export const noise = () => NOISE[Math.floor(Math.random() * NOISE.length)];
