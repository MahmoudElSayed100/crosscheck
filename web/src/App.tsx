import { FormEvent, ReactNode, useEffect, useRef, useState } from "react";
import { Board, Pipeline } from "./Board";
import { commands } from "./commands";
import { type Section, still } from "./kit/kit.js";
import { frame, glide, openTerminal } from "./page";
import { ReportPanel } from "./Report";
import { ICONS, Theatre } from "./Theatre";
import { Recording, useRun } from "./useRun";

const REPO = "https://github.com/MahmoudElSayed100/crosscheck";

const SECTIONS: Section[] = [
  { id: "team", layout: "clusters" },
  { id: "evidence", layout: "grid" },
  { id: "report", layout: "ball" },
  { id: "design", layout: "scatter" },
];
const LINES = ["> one plans, many search, one doubts", "> no quote, no claim", "> disputed? look again, somewhere else"].join("|");

const IDEAS = [
  ["The Skeptic works blind", "It sees the claim and the source, never the searcher's reasoning, so it cannot be talked into agreeing."],
  ["Code checks the quote first", "A quote that is not on the page word for word is rejected before any model is asked."],
  ["Code runs the team", "Budgets, retries, deadlines and the limit of two recheck rounds are enforced, not requested in a prompt."],
  ["Web pages are data", "Page text is fenced off as evidence, and the agents that read it have no tools to misuse."],
];

function Stage({ id, icon, tag, title, dim, children }: {
  id: string; icon: keyof typeof ICONS; tag: string; title: string; dim: string; children: ReactNode;
}) {
  return (
    <section className="k-stage" id={id} aria-labelledby={`${id}-title`}>
      <div className="k-node">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d={ICONS[icon]} />
        </svg>
      </div>
      <p className="k-tag">
        <k-decode>{tag}</k-decode>
      </p>
      <h2 id={`${id}-title`}>
        <k-decode>{title}</k-decode>{" "}
        <span className="dim">
          <k-decode>{dim}</k-decode>
        </span>
      </h2>
      {children}
    </section>
  );
}

export default function App() {
  const run = useRun();
  const [recordings, setRecordings] = useState<Recording[] | null>(null);
  const [canRun, setCanRun] = useState(false);
  const [selected, setSelected] = useState("");
  const [question, setQuestion] = useState("");
  const [formError, setFormError] = useState("");
  const theatre = useRef<HTMLDivElement>(null);
  const started = useRef(false); // the replay starts by itself once, when it first comes into view
  const { state } = run;
  const loaded = run.total > 0;

  const choose = (id: string, autoplay: boolean) => {
    setSelected(id);
    run.open(`recordings/${encodeURIComponent(id)}.jsonl`, autoplay);
  };

  useEffect(() => {
    fetch("api/config")
      .then((r) => (r.ok ? r.json() : null))
      .then((c) => setCanRun(Boolean(c?.live)))
      .catch(() => setCanRun(false));
    fetch("recordings/index.json")
      .then((r) => (r.ok ? r.json() : []))
      .then((list: Recording[]) => {
        setRecordings(list);
        if (list.length) choose(list[0].run_id, false);
      })
      .catch(() => setRecordings([]));
  }, []);

  useEffect(() => {
    if (!loaded || run.live || started.current || !theatre.current) return;
    if (still()) return;
    const seen = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting || started.current) return;
        started.current = true;
        run.start();
      },
      { threshold: 0.55 },
    );
    seen.observe(theatre.current);
    return () => seen.disconnect();
  }, [loaded, run.live]);

  function watch() {
    started.current = true;
    glide(theatre.current);
    run.start();
  }

  async function ask(e: FormEvent) {
    e.preventDefault();
    setFormError("");
    const res = await fetch("api/runs", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (!res.ok) {
      setFormError((await res.json().catch(() => null))?.detail?.toString() ?? "Could not start the run.");
      return;
    }
    setSelected("");
    started.current = true;
    run.follow((await res.json()).run_id);
  }

  // the terminal lives outside React and asks for the state of the moment
  const now = useRef(() => commands(state, { play: watch, pause: run.pause }));
  useEffect(() => {
    now.current = () => commands(state, { play: watch, pause: run.pause });
  });
  useEffect(() => frame({ project: "crosscheck", repo: REPO, sections: SECTIONS, commands: () => now.current() }), []);

  const claims = Object.values(state.claims);
  const count = (v: string) => claims.filter((c) => c.verdict === v).length;

  return (
    <>
      <header className="k-hero">
        <p className="k-pre">
          <k-glitch>{"// MULTI-AGENT RESEARCH"}</k-glitch>
        </p>
        <h1>
          <k-title>
            Cross<b>check</b>
          </k-title>
        </h1>
        <div className="k-sub">
          <k-typed lines={LINES} />
          <p>
            A research team that argues with itself. Every claim faces a Skeptic and gets stamped before it can reach the report.
          </p>
        </div>
        <div className="k-cta">
          <button className="k-btn primary" onClick={watch} disabled={!loaded}>
            Watch them argue ↓
          </button>
          <a className="k-btn ghost" href={REPO}>
            Read the code
          </a>
          <button className="k-btn ghost" onClick={openTerminal} aria-label="Open the terminal">
            <span className="k-mouse">
              press <kbd className="k-key">T</kbd>
            </span>
            open terminal
          </button>
        </div>
        <div className="k-meta">
          <div>
            <span className="k-wheel" aria-hidden="true" /> scroll to start the argument
          </div>
          <div>input: question → output: what survived</div>
        </div>
      </header>

      <main className="k-main">
        <Stage id="team" icon="planner" tag="01 / CROSS-EXAMINE" title="One question," dim="a team that disagrees">
          {canRun && (
            <form className="ask" onSubmit={ask}>
              <input
                className="k-field"
                aria-label="Your research question"
                placeholder="Ask a question to research live"
                value={question}
                minLength={8}
                maxLength={300}
                required
                onChange={(e) => setQuestion(e.target.value)}
              />
              <button className="k-btn primary" disabled={run.live}>
                {run.live ? "Researching…" : "Research"}
              </button>
              {formError && <p role="alert">{formError}</p>}
            </form>
          )}
          {recordings && recordings.length > 1 && (
            <label className="picker">
              Replays
              <select className="k-field" value={selected} onChange={(e) => e.target.value && choose(e.target.value, true)}>
                {!selected && <option value="">Choose a replay</option>}
                {recordings.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.question}
                    {r.synthetic ? " (scripted demo)" : ""}
                  </option>
                ))}
              </select>
            </label>
          )}
          {run.error && <p role="alert">{run.error}</p>}

          {!state.question && !run.live ? (
            <p className="empty">
              {recordings === null || (recordings.length > 0 && !run.error)
                ? "Loading…"
                : canRun
                  ? "Ask a question above to start."
                  : "Nothing to replay yet. Record a run with `crosscheck record`, or set an API key to ask live."}
            </p>
          ) : (
            <div className="k-window console" ref={theatre}>
              <header>guest@elsayed.engineer: ~/crosscheck</header>
              <div className="console-top">
                <h3>
                  <span aria-hidden="true">&gt; </span>
                  {state.question}
                </h3>
                <dl className="meter">
                  {!state.synthetic && (
                    <>
                      <div><dt>Time</dt><dd>{state.elapsed.toFixed(0)} s</dd></div>
                      <div><dt>Cost</dt><dd>${state.usage.cost_usd.toFixed(3)}</dd></div>
                      <div>
                        <dt>Tokens</dt>
                        <dd>{(state.usage.input_tokens + state.usage.output_tokens).toLocaleString("en")}</dd>
                      </div>
                    </>
                  )}
                  <div className="ok"><dt>Supported</dt><dd>{count("supported")}</dd></div>
                  <div className="warn"><dt>Disputed</dt><dd>{count("disputed")}</dd></div>
                  <div className="bad"><dt>Unsupported</dt><dd>{count("unsupported")}</dd></div>
                </dl>
              </div>

              <Theatre state={state} last={run.last} />

              {!run.live && (
                <div className="scrub">
                  <button onClick={run.toggle} aria-label={run.playing ? "Pause replay" : "Play replay"}>
                    {run.playing ? "❚❚" : "▶"}
                  </button>
                  <input
                    type="range"
                    aria-label="Replay position"
                    min={1}
                    max={Math.max(run.total, 1)}
                    value={run.position}
                    style={{ "--done": `${(100 * (run.position - 1)) / Math.max(run.total - 1, 1)}%` } as React.CSSProperties}
                    onChange={(e) => {
                      started.current = true;
                      run.seek(Number(e.target.value));
                    }}
                  />
                  <select className="k-field" aria-label="Replay speed" value={run.speed} onChange={(e) => run.setSpeed(Number(e.target.value))}>
                    <option value={2}>Slow</option>
                    <option value={4}>Normal</option>
                    <option value={12}>Fast</option>
                  </select>
                </div>
              )}
              {state.synthetic && <p className="source-note">Scripted demo: verdicts and report written by hand.</p>}
              <Pipeline state={state} />
              <p className="k-sr" aria-live="polite">
                {state.status === "running" ? `${claims.length} claims so far` : `Run ${state.status}`}
              </p>
            </div>
          )}
        </Stage>

        {state.question && (
          <Stage id="evidence" icon="searcher" tag="02 / EVIDENCE" title="Every claim," dim="on the record">
            {!claims.length && <p className="empty">No claims yet.</p>}
            <Board state={state} />
            {state.failures.length > 0 && (
              <details className="failures">
                <summary>{state.failures.length} things failed and were worked around</summary>
                <ul>
                  {state.failures.map((f, i) => (
                    <li key={i}>
                      {f.what}: {f.why}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </Stage>
        )}

        {state.question && (
          <Stage id="report" icon="writer" tag="03 / REPORT" title="What survived" dim="the Skeptic">
            {state.report ? <ReportPanel state={state} /> : <p className="empty">The Writer is waiting for checked claims.</p>}
          </Stage>
        )}

        <Stage id="design" icon="skeptic" tag="04 / DESIGN" title="Trust nothing" dim="by default">
          <div className="k-grid">
            {IDEAS.map(([name, text]) => (
              <div className="k-card" data-k-reveal="" key={name}>
                <h3>{name}</h3>
                <p>{text}</p>
              </div>
            ))}
          </div>
        </Stage>
      </main>

    </>
  );
}
