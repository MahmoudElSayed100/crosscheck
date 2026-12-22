import { Claim, hostOf, safeUrl, Search, State } from "./reducer";

const STAMP: Record<string, string> = {
  supported: "✓ Supported",
  disputed: "≠ Disputed",
  unsupported: "✕ Unsupported",
  unchecked: "? Not checked",
};

export const claimDomId = (id: string) => `claim-${id}`;

function ClaimCard({ claim, state, number }: { claim: Claim; state: State; number: number }) {
  const parent = claim.parent_claim ? state.claims[claim.parent_claim] : null;
  const pending = !claim.verdict && state.status === "running" && state.mode === "team";
  return (
    <li id={claimDomId(claim.claim_id)} tabIndex={-1} className={`claim ${claim.verdict ?? "pending"}`}>
      <p className="claim-text">
        <span className="num">{number}</span>
        {claim.text}
      </p>
      {claim.verdict ? (
        <span className="stamp" key={claim.verdict}>
          {STAMP[claim.verdict]}
        </span>
      ) : (
        pending && <span className="waiting">Waiting for the Skeptic…</span>
      )}
      <details>
        <summary>Evidence from {hostOf(claim.url)}</summary>
        <blockquote>{claim.quote}</blockquote>
        <a href={safeUrl(claim.url)} target="_blank" rel="noreferrer noopener">
          Open source
        </a>
        {claim.reason && <p className="reason">Skeptic: {claim.reason}</p>}
        {claim.verdict === "supported" && !claim.second_source && (
          <p className="reason">No second source was found, so no contradiction check was made.</p>
        )}
        {claim.counter && (
          <>
            <blockquote className="counter">{claim.counter.quote}</blockquote>
            <a href={safeUrl(claim.counter.url)} target="_blank" rel="noreferrer noopener">
              Contradicting source: {hostOf(claim.counter.url)}
            </a>
          </>
        )}
        {parent && <p className="reason">Recheck of: “{parent.text}”</p>}
      </details>
    </li>
  );
}

function Lane({ search, state, numbers }: { search: Search; state: State; numbers: Map<string, number> }) {
  const claims = Object.values(state.claims).filter((c) => c.search_id === search.search_id);
  const round = Number(search.search_id.slice(1).split("-")[0]);
  const label = { searching: "Searching", reading: "Reading pages", done: "Done", failed: "Failed" };
  return (
    <section className={`lane ${search.status}`} aria-label={`Searcher ${search.search_id}`}>
      <header>
        <span className="agent">{search.parent_claim ? `Recheck ${round}` : "Searcher"}</span>
        <span className="status">{label[search.status]}</span>
      </header>
      <h3>{search.sub_question}</h3>
      <p className="query">
        <span aria-hidden="true">⌕ </span>
        {search.query}
      </p>
      {search.status === "done" && !claims.length && <p className="query">No new evidence found.</p>}
      <ul>
        {claims.map((c) => (
          <ClaimCard key={c.claim_id} claim={c} state={state} number={numbers.get(c.claim_id)!} />
        ))}
      </ul>
    </section>
  );
}

export function claimNumbers(state: State): Map<string, number> {
  return new Map(Object.keys(state.claims).map((id, i) => [id, i + 1]));
}

export function Pipeline({ state }: { state: State }) {
  const searches = Object.values(state.searches);
  const claims = Object.values(state.claims);
  const checked = claims.filter((c) => c.verdict).length;
  const busy = searches.filter((s) => s.status === "searching" || s.status === "reading").length;
  const running = state.status === "running";
  const steps = [
    {
      name: "Planner",
      note: state.sub_questions.length ? `${state.sub_questions.length} sub-questions` : "",
      active: running && state.question !== "" && !searches.length,
    },
    { name: "Searchers", note: searches.length ? `${claims.length} claims` : "", active: running && busy > 0 },
    {
      name: "Skeptic",
      note: state.mode !== "team" ? "switched off" : claims.length ? `${checked}/${claims.length} checked` : "",
      active: running && state.mode === "team" && !busy && checked < claims.length,
    },
    {
      name: "Writer",
      note: state.report ? "report ready" : "",
      active: running && state.writing && !state.report,
    },
  ];
  return (
    <ol className="pipeline" aria-label="Team progress">
      {steps.map((s) => (
        <li key={s.name} className={s.active ? "active" : s.note ? "used" : ""} aria-current={s.active || undefined}>
          <strong>{s.name}</strong>
          <span>{s.active ? "working…" : s.note || "waiting"}</span>
        </li>
      ))}
    </ol>
  );
}

export function Board({ state }: { state: State }) {
  const numbers = claimNumbers(state);
  return (
    <div className="board">
      {Object.values(state.searches).map((s) => (
        <Lane key={s.search_id} search={s} state={state} numbers={numbers} />
      ))}
    </div>
  );
}
