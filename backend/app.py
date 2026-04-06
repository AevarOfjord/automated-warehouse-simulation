# Entrypoint shim — the real app lives in backend/api/app.py.
# This file exists so `uvicorn backend.app:app` continues to work.
from backend.api.app import app, simulation

__all__ = ["app", "simulation"]
