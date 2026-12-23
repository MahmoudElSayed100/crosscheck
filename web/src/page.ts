import { type Kit, mount, type Options } from "./kit/kit.js";
import Lenis from "./kit/vendor/lenis.mjs";

let kit: Kit | null = null;

/** Adds the frame that every page on elsayed.engineer shares: header, theme, background, cursor, terminal, footer. */
export function frame(options: Options) {
  const own = mount({ ...options, Lenis });
  kit = own;
  return () => {
    own.destroy();
    if (kit === own) kit = null;
  };
}

/** Scroll to an element, clear of the header or centred. */
export const glide = (el: Element | null | undefined, centred = false) => kit?.glide(el, { centred });
export const openTerminal = () => kit?.openTerminal();
