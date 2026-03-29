from fastapi.testclient import TestClient

from backend.app import app, simulation


client = TestClient(app)


def setup_function() -> None:
    simulation.reset()


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["currentTick"] == 0


def test_frame_endpoint_advances_simulation() -> None:
    response = client.get("/frame", params={"step": 10})
    assert response.status_code == 200
    payload = response.json()
    assert payload["currentTick"] == 10
    assert payload["warehouse"]["dockZones"]["inbound"]["label"] == "INBOUND"
    assert len(payload["robots"]) == 5


def test_dashboard_endpoint_contains_metrics_and_events() -> None:
    client.get("/frame", params={"step": 40})
    response = client.get("/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert "metrics" in payload
    assert "eventLog" in payload
    assert isinstance(payload["primaryRacks"], list)
    assert isinstance(payload["bufferRacks"], list)


def test_pause_resume_and_speed_controls() -> None:
    paused = client.get("/pause").json()
    tick_before = paused["currentTick"]
    client.get("/frame", params={"step": 10})
    assert client.get("/frame").json()["currentTick"] == tick_before

    client.get("/speed", params={"value": 2})
    client.get("/resume")
    response = client.get("/frame", params={"step": 5})
    assert response.json()["currentTick"] == tick_before + 10
