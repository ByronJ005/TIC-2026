from fastapi.testclient import TestClient

from src.core import config as app_config
from src.main import app


def test_app_lifespan_with_trip_expiration_disabled_and_enabled(monkeypatch):
    # Disabled (default)
    monkeypatch.setattr(app_config.settings, "TRIP_EXPIRATION_ENABLED", False)
    with TestClient(app) as tc:
        assert tc.get("/api/v1/health").status_code == 200
        assert app.state.trip_expiration_task is None

    # Enabled: task spawns cleanly on startup and cancels cleanly on shutdown
    monkeypatch.setattr(app_config.settings, "TRIP_EXPIRATION_ENABLED", True)
    with TestClient(app) as tc2:
        assert tc2.get("/api/v1/health").status_code == 200
        assert app.state.trip_expiration_task is not None
    assert app.state.trip_expiration_task is None
