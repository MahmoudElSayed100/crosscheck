import { FormEvent, useEffect, useState } from "react";
import { Board, Pipeline } from "./Board";
import { ReportPanel } from "./Report";
import { Recording, useRun } from "./useRun";

export default function App() {
  const run = useRun();
  const [recordings, setRecordings] = useState<Recording[] | null>(null);
  const [canRun, setCanRun] = useState(false);
  const [selected, setSelected] = useState("");
  const [question, setQuestion] = useState("");
  const [formError, setFormError] = useState("");
  const { state } = run;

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
    run.follow((await res.json()).run_id);
  }

  const claims = Object.values(state.claims);
  const count = (v: string) => claims.filter((c) => c.verdict === v).length;

  return (
    <div className="page">
      <header className="top">
        <div>
          <h1>Crosscheck</h1>
          <p>A research team that argues with itself. Every claim is stamped before it reaches the report.</p>
        </div>
        {recordings && recordings.length > 0 && (
          <label className="picker">
            Recorded runs
            <select value={selected} onChange={(e) => e.target.value && choose(e.target.value, true)}>
              {!selected && <option value="">Choose a recording</option>}
              {recordings.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.question}
                </option>
              ))}
            </select>
          </label>
        )}
      </header>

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
          <button disabled={run.live}>{run.live ? "Researching…" : "Research"}</button>
          {formError && <p role="alert">{formError}</p>}
        </form>
      )}

      {run.error && <p role="alert">{run.error}</p>}
      {state.synthetic && (
        <p className="banner">Sample data, not a real run. No AI model was called: the steps and verdicts were written by hand.</p>
      )}

      {!state.question && !run.live ? (
        <p className="empty">
          {recordings === null
            ? "Loading…"
            : recordings.length
              ? "Choose a recording to replay."
              : canRun
                ? "No recordings yet. Ask a question above."
                : "No recorded runs yet. Record some with `crosscheck record`, or start with an API key for live mode."}
        </p>
      ) : (
        <main>
          <div className="question">
            <span className="badge">{run.live ? "Live" : state.synthetic ? "Sample" : "Recorded run"}</span>
            <h2>{state.question}</h2>
          </div>

          <dl className="meter">
            <div><dt>Status</dt><dd>{state.status}</dd></div>
            {!state.synthetic && (
              <>
                <div><dt>Time</dt><dd>{state.elapsed.toFixed(0)} s</dd></div>
                <div><dt>Cost</dt><dd>${state.usage.cost_usd.toFixed(3)}</dd></div>
                <div><dt>Tokens</dt><dd>{(state.usage.input_tokens + state.usage.output_tokens).toLocaleString("en")}</dd></div>
              </>
            )}
            <div className="ok"><dt>Supported</dt><dd>{count("supported")}</dd></div>
            <div className="warn"><dt>Disputed</dt><dd>{count("disputed")}</dd></div>
            <div className="bad"><dt>Unsupported</dt><dd>{count("unsupported")}</dd></div>
          </dl>

          {!run.live && (
            <div className="scrub">
              <button onClick={run.toggle} aria-label={run.playing ? "Pause replay" : "Play replay"}>
                {run.playing ? "❚❚ Pause" : "▶ Play"}
              </button>
              <input
                type="range"
                aria-label="Replay position"
                min={1}
                max={Math.max(run.total, 1)}
                value={run.position}
                onChange={(e) => run.seek(Number(e.target.value))}
              />
              <select aria-label="Replay speed" value={run.speed} onChange={(e) => run.setSpeed(Number(e.target.value))}>
                <option value={1}>1×</option>
                <option value={4}>4×</option>
                <option value={16}>16×</option>
              </select>
            </div>
          )}

          <Pipeline state={state} />
          <p className="sr-only" aria-live="polite">
            {state.status === "running" ? `${claims.length} claims so far` : `Run ${state.status}`}
          </p>
          <ReportPanel state={state} />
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
        </main>
      )}
    </div>
  );
}
