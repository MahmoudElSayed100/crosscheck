import { FormEvent, MouseEvent, ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Backdrop, Cursor, DotTitle } from "./Backdrop";
import { Board, Pipeline } from "./Board";
import { Decode, Glitch, Prompt, Typed } from "./Flourish";
import { glide, smoothWheel, still } from "./motion";
import { ReportPanel } from "./Report";
import { Terminal } from "./Terminal";
import { ICONS, Theatre } from "./Theatre";
import { Recording, useRun } from "./useRun";

const REPO = "https://github.com/MahmoudElSayed100/crosscheck";

const SECTIONS = ["team", "evidence", "report", "design"];
const LINES = ["> one plans, many search, one doubts", "> no quote, no claim", "> disputed? look again, somewhere else"];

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
    <section className="stage" id={id} aria-labelledby={`${id}-title`}>
      <svg className="stage-node" viewBox="0 0 24 24" aria-hidden="true">
        <path d={ICONS[icon]} />
      </svg>
      <p className="stage-tag">
        <Decode>{tag}</Decode>
      </p>
      <h2 id={`${id}-title`}>
        <Decode>{title}</Decode>{" "}
        <span className="dim">
          <Decode>{dim}</Decode>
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
  const [terminal, setTerminal] = useState(false);
  const { state } = run;
  const loaded = run.total > 0;

  const choose = (id: string, autoplay: boolean) => {
    setSelected(id);
    run.open(`recordings/${encodeURIComponent(id)}.jsonl`, autoplay);
  };

  useEffect(smoothWheel, []);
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

  function jump(e: MouseEvent<HTMLElement>) {
    const link = (e.target as Element).closest('a[href^="#"]');
    if (!link) return;
    e.preventDefault();
    const id = link.getAttribute("href")!.slice(1);
    history.replaceState(null, "", `#${id}`);
    glide(document.getElementById(id));
  }
  const openTerminal = useCallback((open: boolean) => setTerminal(open), []);
  const controls = {
    play: watch,
    pause: run.pause,
    go(section: string) {
      const el = SECTIONS.includes(section) ? document.getElementById(section) : null;
      glide(el);
      return Boolean(el);
    },
    repo: REPO,
  };

  const claims = Object.values(state.claims);
  const count = (v: string) => claims.filter((c) => c.verdict === v).length;

  return (
    <>
      <Backdrop />
      <Cursor />
      <Terminal open={terminal} setOpen={openTerminal} state={state} controls={controls} />
      <nav className="nav" aria-label="Main">
        <Prompt sections={SECTIONS} />
        <div className="links" onClick={jump}>
          <a href="#team">team</a>
          <a href="#evidence">evidence</a>
          <a href="#report">report</a>
          <a href="#design">design</a>
          <a href={REPO}>github</a>
        </div>
      </nav>

      <header className="hero">
        <Glitch>{"// MULTI-AGENT RESEARCH"}</Glitch>
        <DotTitle />
        <Typed lines={LINES} />
        <p className="sub">
          A research team that argues with itself. Every claim faces a Skeptic and gets stamped before it can reach the report.
        </p>
        <div className="cta">
          <button className="btn primary" onClick={watch} disabled={!loaded}>
            Watch them argue ↓
          </button>
          <a className="btn ghost" href={REPO}>
            Read the code
          </a>
          <button className="btn ghost" onClick={() => setTerminal(true)} aria-label="Open the terminal">
            <span className="key-hint">
              press <kbd>T</kbd>
            </span>
            open terminal
          </button>
        </div>
      </header>

      <main>
        <Stage id="team" icon="planner" tag="01 / CROSS-EXAMINE" title="One question," dim="a team that disagrees">
          {canRun && (
            <form className="ask" onSubmit={ask}>
              <input
                aria-label="Your research question"
                placeholder="Ask a question to research live"
                value={question}
                minLength={8}
                maxLength={300}
                required
                onChange={(e) => setQuestion(e.target.value)}
              />
              <button className="btn primary" disabled={run.live}>
                {run.live ? "Researching…" : "Research"}
              </button>
              {formError && <p role="alert">{formError}</p>}
            </form>
          )}
          {recordings && recordings.length > 1 && (
            <label className="picker">
              Replays
              <select value={selected} onChange={(e) => e.target.value && choose(e.target.value, true)}>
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
            <div className="console" ref={theatre}>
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
                  <select aria-label="Replay speed" value={run.speed} onChange={(e) => run.setSpeed(Number(e.target.value))}>
                    <option value={2}>Slow</option>
                    <option value={4}>Normal</option>
                    <option value={12}>Fast</option>
                  </select>
                </div>
              )}
              {state.synthetic && <p className="source-note">Scripted demo: verdicts and report written by hand.</p>}
              <Pipeline state={state} />
              <p className="sr-only" aria-live="polite">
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
          <div className="ideas">
            {IDEAS.map(([name, text]) => (
              <div key={name}>
                <h3>{name}</h3>
                <p>{text}</p>
              </div>
            ))}
          </div>
        </Stage>
      </main>

      <footer>
        <a href={REPO}>Source and evaluation method on GitHub</a>
        <a href="https://elsayed.engineer/">elsayed.engineer</a>
      </footer>
    </>
  );
}
