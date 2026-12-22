import json

from fastapi.testclient import TestClient

from crosscheck.events import Store
from crosscheck.fake import FakeLLM, FakeReader, FakeSearch
from crosscheck.server import create_app
from crosscheck.state import replay
from crosscheck.team import run_research


class FakeEngine:
    def __init__(self, settings):
        self.settings = settings
        self.store = Store(":memory:")

    async def run(self, question, log, mode="team"):
        return await run_research(question, self.settings, FakeLLM(self.settings), FakeSearch(), FakeReader(),
                                  log=log, mode=mode)


def events_from(response):
    from crosscheck.events import Event

    return [Event.model_validate_json(line[6:]) for line in response.text.splitlines()
            if line.startswith("data: {\"seq\":") and "run_id" in line]


def test_start_a_run_and_stream_it_to_the_end(settings):
    with TestClient(create_app(settings, engine=FakeEngine(settings))) as client:
        assert client.get("/api/config").json() == {"live": True}
        run_id = client.post("/api/runs", json={"question": "How tall is the tower?"}).json()["run_id"]
        events = events_from(client.get(f"/api/runs/{run_id}/stream"))
        assert events[0].type == "run_started" and events[-1].type == "run_finished"
        assert [e.seq for e in events] == list(range(len(events)))
        assert replay(events)["status"] == "complete"
        resumed = events_from(client.get(f"/api/runs/{run_id}/stream", headers={"last-event-id": "3"}))
        assert resumed[0].seq == 4
        assert client.get("/api/runs").json()[0]["run_id"] == run_id


def test_without_a_key_no_run_can_be_started(settings, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    client = TestClient(create_app(settings))
    assert client.get("/api/config").json() == {"live": False}
    assert client.post("/api/runs", json={"question": "How tall is the tower?"}).status_code == 403
    assert client.get("/recordings/index.json").status_code == 200


def test_cross_site_tricks_are_refused(settings):
    client = TestClient(create_app(settings, engine=FakeEngine(settings)))
    body = json.dumps({"question": "How tall is the tower?"})
    assert client.post("/api/runs", content=body, headers={"content-type": "text/plain"}).status_code in (415, 422)
    assert client.get("/api/config", headers={"host": "evil.example"}).status_code == 400
