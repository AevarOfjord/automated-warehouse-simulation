"""Pre-run API: headless warm-start and frame buffer."""

from __future__ import annotations


def test_prerun_captures_frames_with_increasing_ticks(client, sim) -> None:
    # 0.5 simulated minutes × 60 s × 10 ticks/s = 300 ticks (min allowed by API).
    start = client.post("/prerun", params={"minutes": 0.5, "seed": 42, "scenario": "normal_day"})
    assert start.status_code == 200
    body = start.json()
    assert body["frameCount"] == 300
    assert body["seed"] == 42
    assert body["scenarioId"] == "normal_day"

    frames_resp = client.get("/prerun/frames")
    assert frames_resp.status_code == 200
    payload = frames_resp.json()
    assert payload["frameCount"] == 300
    frames = payload["frames"]
    assert len(frames) == 300
    assert frames[0]["currentTick"] < frames[-1]["currentTick"]
    assert frames[0]["snapshotId"] < frames[-1]["snapshotId"]


def test_prerun_frames_404_when_not_ready(client, sim, monkeypatch) -> None:
    import backend.api.state as api_state

    monkeypatch.setattr(api_state.prerun, "ready", False)
    monkeypatch.setattr(api_state.prerun, "frames", [])
    response = client.get("/prerun/frames")
    assert response.status_code == 404
    assert "pre-run" in response.json()["detail"].lower()


def test_prerun_rejects_invalid_minutes(client, sim) -> None:
    response = client.post("/prerun", params={"minutes": 0.1})  # below ge=0.5
    assert response.status_code == 422


def test_prerun_rejects_overlapping_runs(client, sim, monkeypatch) -> None:
    import backend.api.state as api_state

    monkeypatch.setattr(api_state.prerun, "active", True)
    try:
        response = client.post("/prerun", params={"minutes": 0.5})
        assert response.status_code == 409
        assert "already" in response.json()["detail"].lower()
    finally:
        monkeypatch.setattr(api_state.prerun, "active", False)


def test_prerun_thins_long_runs_and_keeps_the_last_tick(client, sim, monkeypatch) -> None:
    from backend.api import routes_prerun

    monkeypatch.setattr(routes_prerun, "MAX_PRERUN_FRAMES", 70)
    body = client.post("/prerun", params={"minutes": 0.5, "seed": 42}).json()
    assert body["ticksPerFrame"] == 5
    assert body["frameCount"] == 60
    frames = client.get("/prerun/frames").json()["frames"]
    assert [frame["currentTick"] for frame in frames[:2]] == [5, 10]
    assert frames[-1]["currentTick"] == 300


def test_prerun_logs_cover_only_the_new_run(client, sim) -> None:
    sim._push_decision("dispatch", "from the run before")
    client.post("/prerun", params={"minutes": 0.5, "seed": 42})
    payload = client.get("/prerun/frames").json()
    for log in (payload["decisions"], payload["events"]):
        assert log
        assert len({entry["id"] for entry in log}) == len(log)
        assert [entry["tick"] for entry in log] == sorted(entry["tick"] for entry in log)
    assert all(entry["summary"] != "from the run before" for entry in payload["decisions"])
    assert all("influences" in frame for frame in payload["frames"])
