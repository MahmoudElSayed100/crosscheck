// Mirror of crosscheck/state.py: the run state is a fold over the event log.

export type Verdict = "supported" | "disputed" | "unsupported" | "unchecked" | null;

export interface Event {
  seq: number;
  run_id: string;
  t: number;
  type: string;
  data: any;
}

export interface Claim {
  claim_id: string;
  search_id: string;
  text: string;
  quote: string;
  source_id: string;
  url: string;
  parent_claim: string | null;
  verdict: Verdict;
  reason: string;
  counter: { url: string; title: string; quote: string } | null;
  second_source: string | null;
}

export interface Search {
  search_id: string;
  sub_question: string;
  query: string;
  parent_claim: string | null;
  status: "searching" | "reading" | "done" | "failed";
  results: { url: string; title: string }[];
}

export interface Sentence {
  text: string;
  claim_ids: string[];
}

export interface Report {
  short_answer: Sentence[];
  details: Sentence[];
  disagreements: Sentence[];
  by: string;
  partial: string | null;
}

export interface State {
  run_id: string | null;
  question: string;
  mode: string;
  synthetic: boolean;
  status: string;
  partial_reason: string | null;
  sub_questions: { question: string; search_query: string; evidence_needed: string }[];
  searches: Record<string, Search>;
  sources: Record<string, { source_id: string; url: string; title: string }>;
  claims: Record<string, Claim>;
  failures: { kind: string; what: string; why: string }[];
  usage: { input_tokens: number; output_tokens: number; searches: number; cost_usd: number };
  report: Report | null;
  writing: boolean;
  round: number;
  elapsed: number;
}

export const emptyState = (): State => ({
  run_id: null,
  question: "",
  mode: "team",
  synthetic: false,
  status: "running",
  partial_reason: null,
  sub_questions: [],
  searches: {},
  sources: {},
  claims: {},
  failures: [],
  usage: { input_tokens: 0, output_tokens: 0, searches: 0, cost_usd: 0 },
  report: null,
  writing: false,
  round: 0,
  elapsed: 0,
});

const round6 = (n: number) => Math.round(n * 1e6) / 1e6;

export function apply(state: State, event: Event): State {
  const d = event.data;
  state.elapsed = Math.max(state.elapsed, event.t);
  switch (event.type) {
    case "run_started":
      Object.assign(state, {
        run_id: event.run_id,
        question: d.question,
        mode: d.mode ?? "team",
        synthetic: d.synthetic ?? false,
      });
      break;
    case "plan_ready":
      state.sub_questions = d.sub_questions;
      break;
    case "search_started":
      state.searches[d.search_id] = { ...d, status: "searching", results: [] };
      break;
    case "search_results": {
      const search = state.searches[d.search_id];
      if (search) Object.assign(search, { results: d.results, status: "reading" });
      break;
    }
    case "search_finished": {
      const search = state.searches[d.search_id];
      if (search) search.status = "done";
      break;
    }
    case "page_read":
      state.sources[d.source_id] = { source_id: d.source_id, url: d.url, title: d.title };
      break;
    case "page_failed":
      state.failures.push({ kind: "page", what: d.url, why: d.error });
      break;
    case "claim_proposed": {
      state.claims[d.claim_id] = { ...d, verdict: null, reason: "", counter: null, second_source: null };
      const search = state.searches[d.search_id];
      if (search) search.status = "done";
      break;
    }
    case "claim_checked": {
      const claim = state.claims[d.claim_id];
      if (claim) {
        const { verdict, reason, counter = null, second_source = null } = d;
        Object.assign(claim, { verdict, reason, counter, second_source });
      }
      break;
    }
    case "recheck_started":
      state.round = d.round;
      break;
    case "agent_failed": {
      state.failures.push({ kind: "agent", what: d.agent, why: d.error });
      const search = state.searches[d.search_id];
      if (search) search.status = "failed";
      break;
    }
    case "usage": {
      const u = state.usage;
      u.input_tokens += d.input_tokens ?? 0;
      u.output_tokens += d.output_tokens ?? 0;
      u.searches += d.searches ?? 0;
      u.cost_usd = round6(u.cost_usd + (d.cost_usd ?? 0));
      break;
    }
    case "budget_exhausted":
      state.partial_reason = d.reason;
      break;
    case "writing_started":
      state.writing = true;
      break;
    case "report_ready":
      state.report = d.report;
      break;
    case "run_finished":
      state.status = d.status;
      for (const s of Object.values(state.searches)) {
        if (s.status !== "done" && s.status !== "failed") s.status = "done";
      }
      break;
  }
  return state;
}

export function replay(events: Event[]): State {
  return events.reduce((state, e) => apply(state, structuredClone(e)), emptyState());
}

/** Only web links are turned into anchors: run data comes from the open web. */
export const safeUrl = (url: string): string | undefined => (/^https?:\/\//i.test(url) ? url : undefined);

export const hostOf = (url: string): string => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
};

/** Playback timing: keep the rhythm of the real run but never leave the viewer waiting. */
export function playbackDelay(events: Event[], index: number, speed: number): number {
  if (index <= 0 || index >= events.length) return 0;
  const gap = (events[index].t - events[index - 1].t) * 1000;
  return Math.min(Math.max(gap / speed, 40), 900 / Math.sqrt(speed / 4));
}

/** Extra time around each verdict, so the stamp can be seen landing. */
export function dwell(events: Event[], index: number, speed: number): number {
  const next = events[index]?.type === "claim_checked" ? 800 : 0;
  const landed = events[index - 1]?.type === "claim_checked" ? 1400 : 0;
  return ((next + landed) * 4) / speed;
}
