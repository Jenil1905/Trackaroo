"""Exercise the offline cutover and verify restart replay using isolated mock instances."""
import asyncio
import importlib.util
from copy import deepcopy
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "mock-tools/app.py"


def load_mock():
    spec = importlib.util.spec_from_file_location("disposable_mock", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.cfg.failure_rate = module.cfg.max_delay_ms = module.cfg.min_delay_ms = 0
    return module


def test_legacy_cutover_preserves_receipts_and_capacity(monkeypatch, tmp_path):
    monkeypatch.delenv("MOCK_DB_PATH", raising=False)
    legacy = load_mock()
    body = {"slot_id": "S0114M", "thread_id": "legacy"}
    assert asyncio.run(legacy.create_ticket(body, "original-key", "after")).status_code == 503
    ledger = asyncio.run(legacy.admin_tickets())
    booked = legacy.SLOTS["S0114M"]["booked"]

    monkeypatch.setenv("MOCK_DB_PATH", str(tmp_path / "mock.sqlite3"))
    first = load_mock()
    bad = deepcopy(ledger)
    bad["count"] += 1
    bad["tickets"].append({**bad["tickets"][0], "ticket_id": "T00002"})
    with pytest.raises(ValueError, match="Inconsistent"):
        first.restore_legacy_ledger(bad)
    assert asyncio.run(first.admin_tickets())["count"] == 0
    first.restore_legacy_ledger(ledger)
    first.restore_legacy_ledger(ledger)
    restarted = load_mock()
    result = asyncio.run(restarted.create_ticket(body, "original-key", None))
    assert result == {"ticket_id": "T00001", "status": "booked", "slot_id": "S0114M", "idempotent_replay": True}
    assert restarted.SLOTS["S0114M"]["booked"] == booked
    assert asyncio.run(restarted.admin_tickets()) == ledger
    with pytest.raises(ValueError, match="already contains"):
        restarted.restore_legacy_ledger({"count": 0, "tickets": []})
