import type { Commands } from "./kit/kit.js";
import { State } from "./reducer";

export interface Player {
  play(): void;
  pause(): void;
}

/** What Crosscheck adds to the terminal. The rest (cd, theme, open github) comes with the kit. */
export function commands(state: State, player: Player): Commands {
  const claims = Object.values(state.claims);
  return {
    play: {
      help: "watch the team argue",
      run(_, terminal) {
        terminal.close();
        player.play();
      },
    },
    pause: {
      help: "stop the replay",
      run() {
        player.pause();
        return "paused.";
      },
    },
    claims: {
      help: "list the claims and their stamps",
      run: () =>
        claims.map((c, i) => `${i + 1}  ${(c.verdict ?? "waiting").padEnd(12)} ${c.text}`).join("\n") ||
        "no claims yet. try 'play'.",
    },
    claim: {
      help: "claim 2: one claim and the Skeptic's reason",
      run(arg) {
        const c = claims[Number(arg) - 1];
        if (!c) return `no such claim. there are ${claims.length} so far.`;
        return `${c.text}\n"${c.quote}"\n${c.verdict ? `${c.verdict}: ${c.reason}` : "the Skeptic has not looked at it yet."}`;
      },
    },
    report: {
      help: "print the report",
      run: () => state.report?.short_answer.map((s) => s.text).join(" ") || "the Writer is waiting for checked claims.",
    },
    eval: {
      help: "how the team is measured",
      run: () =>
        "25 questions, nine with false premises, three setups:\none agent, the team without the Skeptic, the full team.\nrun it: python -m eval.run",
    },
    whoami: { run: () => "guest. unverified. the Skeptic has questions." },
    sudo: { run: () => "permission denied: the Skeptic does not accept authority as evidence." },
  };
}
