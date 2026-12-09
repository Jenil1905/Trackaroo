import importlib.util
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from agent.tools import MockToolClient


@pytest.fixture
def offline_dealership(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate the foundation/provider suites from the dealership transport."""
    monkeypatch.setattr(MockToolClient, "customers", AsyncMock(return_value=[]))
    monkeypatch.setattr(MockToolClient, "slot_view", AsyncMock(return_value=None))
    monkeypatch.setattr(MockToolClient, "create_ticket", AsyncMock(return_value={
        "ticket_id": "T-test", "slot_id": None, "status": "open",
    }))


@pytest.fixture(autouse=True)
def isolated_advisor_db(monkeypatch, tmp_path):
    from secrets import token_urlsafe
    monkeypatch.setenv("ADVISOR_USERNAME", "test-advisor")
    monkeypatch.setenv("ADVISOR_PASSWORD", token_urlsafe(32))
    monkeypatch.setenv("ADVISOR_DB_PATH", str(tmp_path / "advisor.sqlite3"))
    monkeypatch.setenv("ADVISOR_IMPORT_HISTORY", "0")


@pytest.fixture
def server():
    path = Path(__file__).resolve().parents[2] / "mock-tools/app.py"
    spec = importlib.util.spec_from_file_location("workflow_mock", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.cfg.min_delay_ms = module.cfg.max_delay_ms = module.cfg.failure_rate = 0
    return module
