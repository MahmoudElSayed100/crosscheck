"""Run state as a pure fold over events. The web UI has the same reducer in TypeScript."""

from __future__ import annotations

from collections.abc import Iterable

from crosscheck.events import Event


def empty_state() -> dict:
    return {
        "run_id": None,
        "question": "",
        "mode": "team",
        "synthetic": False,
        "status": "running",
        "partial_reason": None,
        "sub_questions": [],
        "searches": {},
        "sources": {},
        "claims": {},
        "failures": [],
        "usage": {"input_tokens": 0, "output_tokens": 0, "searches": 0, "cost_usd": 0.0},
        "report": None,
        "writing": False,
        "round": 0,
        "elapsed": 0.0,
    }


def apply(state: dict, event: Event) -> dict:
    d = event.data
    state["elapsed"] = max(state["elapsed"], event.t)
    match event.type:
        case "run_started":
            state.update(
                run_id=event.run_id,
                question=d["question"],
                mode=d.get("mode", "team"),
                synthetic=d.get("synthetic", False),
            )
        case "plan_ready":
            state["sub_questions"] = d["sub_questions"]
        case "search_started":
            state["searches"][d["search_id"]] = {**d, "status": "searching", "results": []}
        case "search_results":
            search = state["searches"].get(d["search_id"])
            if search:
                search.update(results=d["results"], status="reading")
        case "search_finished":
            search = state["searches"].get(d["search_id"])
            if search:
                search["status"] = "done"
        case "page_read":
            state["sources"][d["source_id"]] = {k: d[k] for k in ("source_id", "url", "title")}
        case "page_failed":
            state["failures"].append({"kind": "page", "what": d["url"], "why": d["error"]})
        case "claim_proposed":
            state["claims"][d["claim_id"]] = {**d, "verdict": None, "reason": "", "counter": None,
                                              "second_source": None}
            search = state["searches"].get(d["search_id"])
            if search:
                search["status"] = "done"
        case "claim_checked":
            claim = state["claims"].get(d["claim_id"])
            if claim:
                claim.update(verdict=d["verdict"], reason=d["reason"], counter=d.get("counter"),
                             second_source=d.get("second_source"))
        case "recheck_started":
            state["round"] = d["round"]
        case "agent_failed":
            state["failures"].append({"kind": "agent", "what": d["agent"], "why": d["error"]})
            search = state["searches"].get(d.get("search_id"))
            if search:
                search["status"] = "failed"
        case "usage":
            usage = state["usage"]
            for key in ("input_tokens", "output_tokens", "searches"):
                usage[key] += d.get(key, 0)
            usage["cost_usd"] = round(usage["cost_usd"] + d.get("cost_usd", 0.0), 6)
        case "budget_exhausted":
            state["partial_reason"] = d["reason"]
        case "writing_started":
            state["writing"] = True
        case "report_ready":
            state["report"] = d["report"]
        case "run_finished":
            state["status"] = d["status"]
            for search in state["searches"].values():
                if search["status"] not in ("done", "failed"):
                    search["status"] = "done"
    return state


def replay(events: Iterable[Event]) -> dict:
    state = empty_state()
    for event in events:
        apply(state, event)
    return state
