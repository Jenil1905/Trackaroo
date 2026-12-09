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
    monkeypatch.setenv("ADVISOR_DB_PATH", str(tmp_path / "advisor.sqlite3"))
    monkeypatch.setenv("ADVISOR_IMPORT_HISTORY", "0")
