from fastapi.testclient import TestClient

from backend.app import app, simulation
from backend.simulation.pathfinding import a_star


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
    assert len(payload["robots"]) == 5
    assert isinstance(payload["primaryRacks"], list)
    assert payload["primaryRacks"][0]["id"] == "A"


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


def test_pathfinding_prefers_fewer_turns_when_distance_is_similar() -> None:
    grid = [[True for _ in range(8)] for _ in range(8)]
    path = a_star({"col": 0, "row": 0}, {"col": 5, "row": 3}, grid)

    directions = []
    for current, nxt in zip(path, path[1:]):
        step = (nxt["col"] - current["col"], nxt["row"] - current["row"])
        if step != (0, 0):
            directions.append(step)

    turns = sum(1 for previous, current in zip(directions, directions[1:]) if previous != current)
    assert turns <= 1
