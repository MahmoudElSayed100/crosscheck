import { useEffect, useState } from "react";
import { STAMP } from "./Board";
import { glide } from "./page";
import { Claim, hostOf, State } from "./reducer";

type Point = { x: number; y: number };

export const ICONS = {
  planner: "M12 4v5M12 9H5v5M12 9h7v5M12 9v5M3 14h4v4H3zM10 14h4v4h-4zM17 14h4v4h-4z",
  searcher: "M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13M15.5 15.5 21 21",
  skeptic: "M9 13c0-3-2-4-2-6.500a5 5 0 0 1 10 0C17 9 15 10 15 13M5 13h14v4H5zM4 21h16",
  writer: "M4 20l1-5L16 4l4 4L9 19zM13 7l4 4",
};

function useNarrow() {
  const query = "(max-width: 900px)";
  const [narrow, setNarrow] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const media = window.matchMedia(query);
    const change = () => setNarrow(media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  return narrow;
}

/** Labels sit under a node, or beside it on phones where the graph runs downwards. */
function Node({ at, r, icon, name, note = "", tone, gap = 17, beside = false }: {
  at: Point; r: number; icon: keyof typeof ICONS; name: string; note?: string; tone: string; gap?: number; beside?: boolean;
}) {
  const scale = (r * 1.05) / 24;
  return (
    <g className={`node ${tone}`} transform={`translate(${at.x} ${at.y})`}>
      <circle className="halo" r={r + 7} />
      <circle className="disc" r={r} />
      <path className="glyph" d={ICONS[icon]} transform={`scale(${scale}) translate(-12 -12)`} />
      <g className={beside ? "beside" : ""} transform={beside ? `translate(${r + gap} 0)` : `translate(0 ${r + gap})`}>
        {name && <text className="name">{name}</text>}
        {note && <text className="note" y={14}>{note}</text>}
      </g>
    </g>
  );
}

/** The team as a graph. Everything here is a function of the run state, so scrubbing works both ways. */
function Graph({ state, judged }: { state: State; judged: string | null }) {
  const narrow = useNarrow();
  const searches = Object.values(state.searches);
  const claims = Object.values(state.claims);
  const running = state.status === "running";
  const planned = state.sub_questions.length || 3;
  const slots = Math.max(searches.length, planned);

  const [w, h] = narrow ? [360, 336] : [660, 460];
  const spot = (along: number, across: number): Point => (narrow ? { x: across, y: along } : { x: along, y: across });
  const middle = narrow ? 180 : 215;
  const planner = spot(narrow ? 28 : 56, middle);
  const skeptic = spot(narrow ? 198 : 440, middle);
  const writer = spot(narrow ? 292 : 604, middle);
  const span = narrow ? 330 : 390;
  const searcher = (i: number) => spot(narrow ? 94 : 235, middle - span / 2 + (span * (i + 0.5)) / slots);
  const r = slots > 6 ? 13 : 18;

  const curve = (a: Point, b: Point, bend = 0) => {
    const m = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    return narrow
      ? `M${a.x} ${a.y}C${a.x + bend} ${m.y} ${b.x + bend} ${m.y} ${b.x} ${b.y}`
      : `M${a.x} ${a.y}C${m.x} ${a.y + bend} ${m.x} ${b.y + bend} ${b.x} ${b.y}`;
  };

  const cited = new Set(
    state.report ? [...state.report.short_answer, ...state.report.details].flatMap((s) => s.claim_ids) : [],
  );
  const around = (centre: Point, radius: number, i: number, n: number, from = 0): Point => {
    const turn = from - Math.PI / 2 + (i * 2 * Math.PI) / Math.max(n, 1);
    return { x: centre.x + Math.cos(turn) * radius, y: centre.y + Math.sin(turn) * radius };
  };
  const inReport = claims.filter((c) => cited.has(c.claim_id));
  const place = (c: Claim, i: number): Point => {
    if (cited.has(c.claim_id)) return around(writer, 42, inReport.indexOf(c), inReport.length, narrow ? Math.PI / 4 : 0);
    if (c.verdict) return around(skeptic, 54, i, Math.max(claims.length, 6), narrow ? Math.PI / 6 : 0);
    const from = searcher(searches.findIndex((s) => s.search_id === c.search_id));
    const mates = claims.filter((m) => m.search_id === c.search_id);
    const share = 0.36 + 0.16 * mates.indexOf(c);
    return { x: from.x + (skeptic.x - from.x) * share, y: from.y + (skeptic.y - from.y) * share };
  };

  const busy = searches.some((s) => s.status === "searching" || s.status === "reading");
  const waiting = claims.some((c) => !c.verdict);
  const team = state.mode === "team";
  const checking = running && team && waiting && !busy;
  const verdict = judged ? state.claims[judged]?.verdict : null;
  const checked = claims.filter((c) => c.verdict).length;

  return (
    <svg className="graph" viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
      {Array.from({ length: slots }, (_, i) => {
        const s = searches[i];
        const at = searcher(i);
        const live = running && (s?.status === "searching" || s?.status === "reading");
        const again = Boolean(s?.parent_claim);
        const waitingHere = s && claims.some((c) => c.search_id === s.search_id && !c.verdict);
        return (
          <g key={i}>
            <path className={`edge ${again ? "again" : ""} ${live ? "flow" : ""} ${s ? "on" : ""}`}
              d={again ? curve(skeptic, at, 34) : curve(planner, at)} />
            <path className={`edge ${s?.status === "done" ? "on" : ""} ${running && waitingHere ? "flow" : ""}`}
              d={curve(at, skeptic)} />
          </g>
        );
      })}
      <path className={`edge ${state.writing ? "on" : ""} ${running && state.writing ? "flow" : ""}`}
        d={curve(skeptic, writer)} />

      <Node at={planner} r={22} icon="planner" name="Planner"
        note={state.sub_questions.length ? `${state.sub_questions.length} questions` : running ? "thinking" : ""} beside={narrow}
        tone={running && !searches.length ? "active" : state.sub_questions.length ? "used" : ""} />
      {Array.from({ length: slots }, (_, i) => {
        const s = searches[i];
        const live = running && (s?.status === "searching" || s?.status === "reading");
        const tone = !s ? "" : s.status === "failed" ? "failed" : live ? "active" : "used";
        const name = slots > 6 ? "" : live ? s.status : s?.parent_claim ? "recheck" : "searcher";
        return <Node key={i} at={searcher(i)} r={r} icon="searcher" name={name}
          tone={`${tone} ${s?.parent_claim ? "again" : ""}`} />;
      })}
      <circle className="orbit" cx={skeptic.x} cy={skeptic.y} r={54} />
      {verdict && <circle key={judged} className={`shock ${verdict}`} cx={skeptic.x} cy={skeptic.y} r={34} />}
      <Node at={skeptic} r={34} icon="skeptic" name="Skeptic" gap={narrow ? 34 : 46} beside={narrow}
        note={!team ? "switched off" : claims.length ? `${checked}/${claims.length} checked` : "waiting"}
        tone={checking ? "active big" : checked ? "used big" : "big"} />
      <Node at={writer} r={24} icon="writer" name="Writer" gap={narrow ? 36 : 46} beside={narrow}
        tone={running && state.writing && !state.report ? "active" : state.report ? "used" : ""} />

      {claims.map((c, i) => {
        const at = place(c, i);
        return (
          <g key={c.claim_id} className={`token ${c.verdict ?? "pending"} ${judged === c.claim_id ? "now" : ""}`}
            style={{ transform: `translate(${at.x}px, ${at.y}px)` }}>
            <circle r={10} />
            <text y={3.5}>{i + 1}</text>
          </g>
        );
      })}
    </svg>
  );
}

/** Where a claim is held up against its source and stamped. */
function Desk({ state, claim, number }: { state: State; claim: Claim | null; number: number }) {
  const total = Object.keys(state.claims).length;
  const finished = state.status !== "running" || Boolean(state.report);
  if (finished && state.report) {
    return (
      <div className="desk final" key="final">
        <p className="desk-tag">writer: checked claims only</p>
        <p className="desk-answer">{state.report.short_answer.map((s) => s.text).join(" ") || "Nothing survived the check."}</p>
        {/* a mouse shortcut: this panel is hidden from screen readers, and the header has the same link */}
        <a className="k-btn ghost" href="#report" tabIndex={-1} onClick={(e) => {
          e.preventDefault();
          glide(document.getElementById("report"));
        }}>Read it with citations</a>
      </div>
    );
  }
  if (!claim) {
    const words = state.writing
      ? "The Writer has the floor."
      : Object.keys(state.searches).length
        ? state.round
          ? "Doubtful claims go back. Searchers look elsewhere."
          : "Searchers are reading. No claim is trusted yet."
        : "Splitting the question…";
    return (
      <div className="desk idle" key="idle">
        <p className="desk-tag">skeptic: standing by</p>
        <p className="desk-answer">{words}</p>
      </div>
    );
  }
  return (
    <div className={`desk ${claim.verdict ?? "pending"}`} key={claim.claim_id}>
      <p className="desk-tag">
        skeptic: {claim.verdict ? "stamped" : "examining"} claim {number} of {total}
      </p>
      <p className="desk-claim">{claim.text}</p>
      <div className="exhibit">
        <span>{hostOf(claim.url)}</span>
        <q>{claim.quote}</q>
      </div>
      {claim.counter && (
        <div className="exhibit against">
          <span>but {hostOf(claim.counter.url)}</span>
          <q>{claim.counter.quote}</q>
        </div>
      )}
      {claim.verdict ? (
        <>
          <p className="desk-reason">{claim.reason}</p>
          <span className={`slam ${claim.verdict}`}>{STAMP[claim.verdict].slice(2)}</span>
        </>
      ) : (
        <span className="scan" />
      )}
    </div>
  );
}

export function Theatre({ state, last }: { state: State; last: { type: string; claim: string | null } }) {
  const claims = Object.values(state.claims);
  const pending = claims.find((c) => !c.verdict);
  const busy = Object.values(state.searches).some((s) => s.status === "searching" || s.status === "reading");
  const stamped = last.type === "claim_checked" ? last.claim : null;
  const shown = stamped ? state.claims[stamped] : state.writing || busy || state.mode !== "team" ? null : pending ?? null;
  return (
    <div className="theatre">
      <Graph state={state} judged={stamped} />
      <div className="bench" aria-hidden="true">
        <Desk state={state} claim={shown} number={shown ? claims.indexOf(shown) + 1 : 0} />
      </div>
    </div>
  );
}
