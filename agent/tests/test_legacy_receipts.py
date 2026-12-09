"""Upgrade old advisor rows using the real mock's commit and receipt semantics."""

import asyncio
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from agent.advisor_store import AdvisorStore, overview
from agent.api import app
from agent.models import fingerprint, validate_ticket
from agent.orchestration import ThreadUsage, process_thread
from agent.tests.test_dealership import Dealership, fields, message, thread
from agent.tests.test_idempotency import counted_provider, running
from agent.tools import ticket_key


def save_legacy(source, ticket, task14=False):
    """Write the columns present on disk before receipt classification."""
    path = Path(os.environ["ADVISOR_DB_PATH"])
    info = overview(source, ticket, "Saved advisor name")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE requests (
            id INTEGER PRIMARY KEY, thread_id TEXT NOT NULL UNIQUE,
            thread TEXT NOT NULL, ticket TEXT NOT NULL, overview TEXT NOT NULL,
            activity TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new',
            reviewed INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1)""")
        db.execute("""INSERT INTO requests VALUES (9,?,?,?,?,?,'follow_up',1,7)""",
                   (source["thread_id"], json.dumps(source), json.dumps(ticket, sort_keys=True),
                    json.dumps(info), info["last_activity"]))
        if task14:
            db.execute("ALTER TABLE requests ADD COLUMN fingerprint TEXT NOT NULL DEFAULT ''")
            db.execute("UPDATE requests SET fingerprint=?", (fingerprint(source),))
            db.execute("ALTER TABLE requests ADD COLUMN usage_status TEXT NOT NULL DEFAULT 'unknown'")
        db.row_factory = sqlite3.Row
        return dict(db.execute("SELECT * FROM requests").fetchone())


@pytest.mark.parametrize("keep_receipt", [True, False], ids=["mock-has-receipt", "mock-lost-receipt"])
@pytest.mark.parametrize("task14", [False, True], ids=["old-schema", "already-upgraded-to-14"])
def test_lost_legacy_booking_requires_reconciliation(server, keep_receipt, task14):
    async def check():
        source = thread()
        desk = Dealership(server)
        dispatch = desk.dispatch
        before = server.SLOTS["S0114M"]["booked"]

        async def lose_responses(request):
            response = await dispatch(request)
            if request.url.path == "/create_ticket":
                assert response.status_code == 200
                raise httpx.ReadTimeout("Receipt lost after commit", request=request)
            return response

        desk.dispatch = lose_responses
        # The compatibility workflow retains the old behavior after all three receipts are lost.
        legacy = await desk.process(source)
        assert legacy["booking"] == {"status": "awaiting_customer", "slot_id": None, "ticket_id": None}
        key = ticket_key(source["thread_id"])
        assert server.IDEM[key]["ticket_id"] == "T00001"
        assert len(server.TICKETS) == 1 and server.SLOTS["S0114M"]["booked"] == before + 1
        original = save_legacy(source, legacy, task14)
        if not keep_receipt:
            server.load_state()  # This per-test mock owns no real advisor or dealership data.
        assert (key in server.IDEM) == keep_receipt
        ticket_count, booked = len(server.TICKETS), server.SLOTS["S0114M"]["booked"]
        provider, retry_desk = counted_provider(), Dealership(server)

        for _ in range(2):
            async with running(retry_desk, provider) as client:
                response = await client.post("/process", json=source)
                assert response.status_code == 409
                assert response.json()["detail"]["code"] == "legacy_ticket_unconfirmed"
                assert "x-idempotent-replay" not in response.headers and "retry-after" not in response.headers
                changed = await client.post("/process", json={**source, "dealership": "Different"})
                assert changed.status_code == 409 and "different content" in changed.json()["detail"]
                with closing(app.state.advisor.connect()) as db:
                    row = db.execute("SELECT * FROM requests").fetchone()
                    assert {k: row[k] for k in original} == original
                    assert row["ticket_receipt_missing"] == 1
                    assert db.execute("SELECT COUNT(*) FROM pending_submissions").fetchone()[0] == 0
        provider.extract.assert_not_awaited()
        assert retry_desk.writes == retry_desk.reads == []
        assert len(server.TICKETS) == ticket_count and server.SLOTS["S0114M"]["booked"] == booked

    asyncio.run(check())


@pytest.mark.parametrize("receipt_confirmed", [True, False])
def test_legacy_nonbooking_still_required_a_ticket(server, receipt_confirmed):
    async def check():
        source = thread(message("How do I pay?"))
        desk = Dealership(server, None if receipt_confirmed else "always_after")
        legacy = await desk.process(source, fields(intent="payment_query", requested_slot=None,
                                                   slot_requested=False, consent_message_id=None))
        assert legacy["booking"] == {"status": "not_needed", "slot_id": None,
                                     "ticket_id": "T00001" if receipt_confirmed else None}
        original = save_legacy(source, legacy)
        provider, retry_desk = counted_provider(), Dealership(server)
        for _ in range(2):
            async with running(retry_desk, provider) as client:
                response = await client.post("/process", json=source)
                assert response.status_code == (200 if receipt_confirmed else 409)
                if receipt_confirmed:
                    assert validate_ticket(response.json()) == legacy
                    assert response.headers["x-idempotent-replay"] == "true"
                else:
                    assert response.json()["detail"]["code"] == "legacy_ticket_unconfirmed"
                with closing(app.state.advisor.connect()) as db:
                    row = db.execute("SELECT * FROM requests").fetchone()
                    assert {k: row[k] for k in original} == original
                    assert bool(row["ticket_receipt_missing"]) == (not receipt_confirmed)
        provider.extract.assert_not_awaited()
        assert retry_desk.writes == retry_desk.reads == []
        assert len(server.TICKETS) == 1

    asyncio.run(check())


def test_null_receipt_in_extraction_and_pending_plan_is_legitimate(server):
    async def check():
        source = thread()
        draft = await process_thread(source, None, ThreadUsage(), tools=None)
        assert validate_ticket(draft)["booking"]["ticket_id"] is None
        store = AdvisorStore(Path(os.environ["ADVISOR_DB_PATH"]))
        store.initialize()
        digest = fingerprint(source)
        store.claim(source["thread_id"], digest)
        store.checkpoint(source["thread_id"], digest, {"ticket": draft, "name": None}, "complete")
        provider, desk = counted_provider(), Dealership(server)
        async with running(desk, provider) as client:
            response = await client.post("/process", json=source)
            assert response.status_code == 200 and response.headers["x-idempotent-replay"] == "false"
            assert response.json()["booking"]["ticket_id"] == "T00001"
            assert len(server.TICKETS) == 1 and desk.writes[0][0] == ticket_key(source["thread_id"])
            provider.extract.assert_not_awaited()

    asyncio.run(check())
