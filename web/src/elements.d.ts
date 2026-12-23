import type { DetailedHTMLProps, HTMLAttributes } from "react";

type Plain = DetailedHTMLProps<HTMLAttributes<HTMLElement>, HTMLElement>;

declare module "react" {
  namespace JSX {
    interface IntrinsicElements {
      "k-title": Plain;
      "k-decode": Plain;
      "k-glitch": Plain;
      "k-typed": Plain & { lines: string };
    }
  }
}
