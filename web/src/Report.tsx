import { useState } from "react";
import { claimDomId, claimNumbers } from "./Board";
import { hostOf, Sentence, State } from "./reducer";

function Citation({ id, number, state }: { id: string; number: number; state: State }) {
  const claim = state.claims[id];
  const tip = `tip-${id}`;
  const [hidden, setHidden] = useState(false); // Escape closes the tooltip
  const show = () => {
    const card = document.getElementById(claimDomId(id));
    if (!card) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    card.querySelector("details")?.setAttribute("open", "");
    card.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
    card.focus({ preventScroll: true });
  };
  return (
    <span
      className={hidden ? "cite hidden-tip" : "cite"}
      onKeyDown={(e) => e.key === "Escape" && setHidden(true)}
      onMouseLeave={() => setHidden(false)}
      onBlur={() => setHidden(false)}
    >
      <button className={claim.verdict ?? ""} onClick={show} aria-describedby={tip} aria-label={`Citation ${number}`}>
        {number}
      </button>
      <span role="tooltip" id={tip} className="tip">
        <span className="tip-quote">“{claim.quote}”</span>
        <span className="tip-source">
          {hostOf(claim.url)}
          {claim.verdict ? ` · ${claim.verdict}` : " · not checked"}
        </span>
      </span>
    </span>
  );
}

function Sentences({ items, state }: { items: Sentence[]; state: State }) {
  const numbers = claimNumbers(state);
  return (
    <>
      {items.map((s, i) => (
        <span key={i}>
          {s.text}
          {s.claim_ids
            .filter((id) => state.claims[id])
            .map((id) => (
              <Citation key={id} id={id} number={numbers.get(id)!} state={state} />
            ))}{" "}
        </span>
      ))}
    </>
  );
}

export function ReportPanel({ state }: { state: State }) {
  const report = state.report;
  if (!report) return null;
  return (
    <article className="report" aria-labelledby="report-title">
      <h2 id="report-title">Report</h2>
      {report.partial && <p className="partial">Partial report: the run stopped early ({report.partial}).</p>}
      {report.by === "fallback" && <p className="partial">The writer did not run. These are the raw claims.</p>}
      <p className="lead">
        {report.short_answer.length ? (
          <Sentences items={report.short_answer} state={state} />
        ) : (
          "No sentence survived the citation check."
        )}
      </p>
      {report.details.length > 0 && (
        <p>
          <Sentences items={report.details} state={state} />
        </p>
      )}
      {report.disagreements.length > 0 && (
        <>
          <h3>Where sources disagree</h3>
          <ul>
            {report.disagreements.map((s, i) => (
              <li key={i}>
                <Sentences items={[s]} state={state} />
              </li>
            ))}
          </ul>
        </>
      )}
    </article>
  );
}
