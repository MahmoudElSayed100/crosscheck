import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import { State } from "./reducer";

export interface Controls {
  play(): void;
  pause(): void;
  go(section: string): boolean;
  repo: string;
}

const HELP = `commands:
  play          watch the team argue
  pause         stop the replay
  claims        list the claims and their stamps
  claim 2       read one claim and the Skeptic's reason
  report        print the report
  eval          how the team is measured
  cd evidence   go to team, evidence, report or design
  cd ..         back to elsayed.engineer
  open github   read the code
  clear, exit`;

function answer(raw: string, state: State, controls: Controls): string {
  const [name, ...rest] = raw.trim().toLowerCase().split(/\s+/);
  const arg = rest.join(" ");
  const claims = Object.values(state.claims);
  switch (name) {
    case "help":
      return HELP;
    case "play":
    case "run":
      controls.play();
      return "replay started.";
    case "pause":
    case "stop":
      controls.pause();
      return "paused.";
    case "claims":
      return claims.map((c, i) => `${i + 1}  ${(c.verdict ?? "waiting").padEnd(12)} ${c.text}`).join("\n") || "no claims yet. try 'play'.";
    case "claim": {
      const c = claims[Number(arg) - 1];
      if (!c) return `no such claim. there are ${claims.length} so far.`;
      return `${c.text}\n"${c.quote}"\n${c.verdict ? `${c.verdict}: ${c.reason}` : "the Skeptic has not looked at it yet."}`;
    }
    case "report":
      return state.report?.short_answer.map((s) => s.text).join(" ") || "the Writer is waiting for checked claims.";
    case "eval":
      return "25 questions, nine with false premises, three setups:\none agent, the team without the Skeptic, the full team.\nrun it: python -m eval.run";
    case "ls":
      return "team/  evidence/  report/  design/";
    case "whoami":
      return "guest. unverified. the Skeptic has questions.";
    case "cd":
      if (arg === ".." || arg === "~") {
        window.location.href = "https://elsayed.engineer/";
        return "going home…";
      }
      return controls.go(arg.replace(/\/$/, "")) ? "" : `no such section: ${arg}`;
    case "open":
      if (arg !== "github") return "try 'open github'.";
      window.open(controls.repo, "_blank", "noopener");
      return "opening github…";
    case "sudo":
      return "permission denied: the Skeptic does not accept authority as evidence.";
    default:
      return `unsupported claim: '${raw.trim()}' is a command. try 'help'.`;
  }
}

/** Press T, as on elsayed.engineer. */
export function Terminal({ open, setOpen, state, controls }: {
  open: boolean; setOpen: (open: boolean) => void; state: State; controls: Controls;
}) {
  const [lines, setLines] = useState<string[]>(["welcome to crosscheck. type 'help' to look around."]);
  const [text, setText] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const body = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const key = (e: globalThis.KeyboardEvent) => {
      if (e.key.toLowerCase() !== "t" || e.metaKey || e.ctrlKey || e.altKey || e.defaultPrevented) return;
      if ((e.target as Element).closest?.('input:not([type="range"]), select, textarea')) return;
      e.preventDefault();
      setOpen(true);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [setOpen]);

  useEffect(() => {
    if (!open) return;
    const before = document.activeElement as HTMLElement | null;
    input.current?.focus();
    return () => before?.focus({ preventScroll: true });
  }, [open]);

  useEffect(() => {
    if (body.current) body.current.scrollTop = body.current.scrollHeight;
  }, [lines, open]);

  if (!open) return null;

  function submit(e: FormEvent) {
    e.preventDefault();
    const raw = text;
    setText("");
    const word = raw.trim().toLowerCase();
    if (word === "exit" || word === "quit") return setOpen(false);
    if (word === "clear") return setLines([]);
    const out = word ? answer(raw, state, controls) : "";
    setLines((all) => [...all, `$ ${raw}`, ...(out ? [out] : [])]);
    if (word.startsWith("play") || word === "run" || (word.startsWith("cd ") && !out)) setOpen(false);
  }
  function keys(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape") setOpen(false);
    if (e.key !== "Tab") return;
    e.preventDefault(); // two stops: the prompt and the close button
    const close = e.currentTarget.querySelector("button")!;
    (document.activeElement === close ? input.current! : close).focus();
  }

  return (
    <div className="term" data-lenis-prevent onClick={(e) => e.target === e.currentTarget && setOpen(false)}>
      <div className="term-window" role="dialog" aria-modal="true" aria-label="Terminal" onKeyDown={keys}>
        <div className="term-head">
          <span>guest@crosscheck: type 'help'</span>
          <button onClick={() => setOpen(false)}>esc ✕</button>
        </div>
        <div className="term-body" ref={body} onClick={() => input.current?.focus()}>
          <div role="log">
            {lines.map((l, i) => (
              <div key={i} className={l.startsWith("$ ") ? "echo" : ""}>
                {l}
              </div>
            ))}
          </div>
          <form onSubmit={submit}>
            <span aria-hidden="true">guest@crosscheck:~$</span>
            <input ref={input} aria-label="Command" value={text} onChange={(e) => setText(e.target.value)}
              autoComplete="off" autoCapitalize="off" spellCheck={false} />
          </form>
        </div>
      </div>
    </div>
  );
}
