import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { playbackDelay, replay, safeUrl } from "../src/reducer";
import { parseJsonl } from "../src/useRun";

const read = (name: string) => readFileSync(new URL(name, import.meta.url), "utf8");

describe("reducer", () => {
  const events = parseJsonl(read("fixture.jsonl"));

  it("rebuilds the same state as the Python reducer", () => {
    expect(replay(events)).toEqual(JSON.parse(read("fixture.state.json")));
  });

  it("does not mutate the event log while replaying", () => {
    const before = JSON.stringify(events);
    replay(events);
    expect(replay(events.slice(0, 5)).status).toBe("running");
    expect(JSON.stringify(events)).toBe(before);
  });

  it("only links to web addresses", () => {
    expect(safeUrl("javascript:alert(1)")).toBeUndefined();
    expect(safeUrl("https://example.org")).toBeDefined();
  });

  it("never stalls the replay for long", () => {
    for (let i = 1; i < events.length; i++) expect(playbackDelay(events, i, 4)).toBeLessThanOrEqual(900);
  });
});
