import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { dwell, Event, playbackDelay, replay } from "./reducer";

export interface Recording {
  run_id: string;
  question: string;
  claims: number;
  disputed: number;
  unsupported: number;
  cost_usd: number;
  seconds: number;
  synthetic?: boolean;
}

export function parseJsonl(text: string): Event[] {
  return text
    .split("\n")
    .filter((l) => l.trim())
    .map((l) => JSON.parse(l));
}

/** One run on screen: a finished recording being replayed, or a live one streaming in. */
export function useRun() {
  const [events, setEvents] = useState<Event[]>([]);
  const [position, setPosition] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4);
  const [live, setLive] = useState(false);
  const [error, setError] = useState("");
  const source = useRef<EventSource | null>(null);
  const request = useRef(0);

  const stop = () => {
    source.current?.close();
    source.current = null;
    request.current += 1;
  };
  useEffect(() => stop, []);

  const open = useCallback(async (url: string, autoplay: boolean) => {
    stop();
    const mine = request.current;
    setLive(false);
    setError("");
    try {
      const res = await fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const loaded = parseJsonl(await res.text());
      if (mine !== request.current) return;
      setEvents(loaded);
      setPosition(autoplay ? 1 : loaded.length);
      setPlaying(autoplay);
    } catch (e) {
      setError(`Could not load that run (${(e as Error).message}).`);
    }
  }, []);

  const follow = useCallback((runId: string) => {
    stop();
    setEvents([]);
    setPosition(0);
    setPlaying(false);
    setError("");
    setLive(true);
    const es = new EventSource(`api/runs/${encodeURIComponent(runId)}/stream`);
    source.current = es;
    es.onmessage = (m) => {
      const event: Event = JSON.parse(m.data);
      setEvents((all) => (all.some((e) => e.seq === event.seq) ? all : [...all, event]));
      if (event.type === "run_finished") {
        es.close();
        setLive(false);
      }
    };
    es.addEventListener("end", () => {
      es.close();
      setLive(false);
    });
  }, []);

  useEffect(() => {
    if (!playing) return;
    if (position >= events.length) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(() => setPosition((p) => p + 1), playbackDelay(events, position, speed) + dwell(events, position, speed));
    return () => clearTimeout(timer);
  }, [playing, position, events, speed]);

  const shown = live ? events.length : position;
  const state = useMemo(() => replay(events.slice(0, shown)), [events, shown]);

  const latest = events[shown - 1];

  return {
    state,
    last: { type: latest?.type ?? "", claim: (latest?.data.claim_id as string) ?? null },
    total: events.length,
    position: shown,
    playing,
    speed,
    live,
    error,
    open,
    follow,
    setSpeed,
    seek(n: number) {
      setPlaying(false);
      setPosition(n);
    },
    start() {
      setPosition(1);
      setPlaying(true);
    },
    pause() {
      setPlaying(false);
    },
    toggle() {
      if (!playing && position >= events.length) setPosition(1);
      setPlaying(!playing);
    },
  };
}
