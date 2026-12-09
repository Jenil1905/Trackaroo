"""Exercise the HTTP boundary, original mock, persisted records and upstream call counts."""

import asyncio
import json
import sqlite3
from contextlib import asynccontextmanager, closing
from copy import deepcopy
from unittest.mock import AsyncMock

import httpx
import pytest

from agent.tests.advisor_auth import credentials
from agent.api import app
from agent.advisor_store import AdvisorStore
from agent.models import fingerprint
from agent.tests.test_advisor import captured
from agent.tests.test_dealership import Dealership, Extractor, fields, message, thread
from agent.tools import MockToolClient, ticket_key


@asynccontextmanager
async def running(desk, provider):
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.MockTransport(desk.dispatch), base_url="http://tools"
    ) as transport:
        app.state.provider = provider
        app.state.tools = MockToolClient(transport)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://agent", auth=credentials()) as client:
            yield client


def counted_provider():
    provider = Extractor(fields())
    provider.extract = AsyncMock(wraps=provider.extract)
    return provider


def stored_row(tid):
    with closing(app.state.advisor.connect()) as db:
        return dict(db.execute("SELECT * FROM requests WHERE thread_id=?", (tid,)).fetchone())


def reverse_keys(obj):
    if isinstance(obj, dict):
        return {k: reverse_keys(obj[k]) for k in reversed(obj)}
    if isinstance(obj, list):
        return [reverse_keys(item) for item in obj]
    return obj


@pytest.mark.parametrize("handling", ["new", "in_progress", "follow_up", "resolved"])
def test_replay_and_conflict_preserve_every_column(server, handling):
    async def check():
        source = thread(tid="मैन्युअल-α")
        desk, provider = Dealership(server), counted_provider()
        before = server.SLOTS["S0114M"]["booked"]
        async with running(desk, provider) as client:
            first = await client.post("/process", json=source)
            assert first.status_code == 200 and first.headers["X-Idempotent-Replay"] == "false"
            assert first.json()["booking"]["slot_id"] == "S0114M"
            row, = (await client.get("/api/advisor/requests")).json()
            url = f"/api/advisor/requests/{row['id']}"
            for action in (handling, "review_booking"):
                row = (await client.patch(url, json={"action": action, "version": row["version"]})).json()
            saved = stored_row(source["thread_id"])
            calls = (list(desk.reads), list(desk.writes))
        async with running(desk, provider) as restarted:
            replay = await restarted.post("/process", json=reverse_keys(source))
            assert replay.status_code == 200 and replay.json() == first.json()
            assert replay.headers["X-Idempotent-Replay"] == "true"
            assert replay.headers["X-LLM-Usage"] == first.headers["X-LLM-Usage"]
            for field in ("text", "now", "dealership"):
                different = deepcopy(source)
                if field == "text":
                    different["messages"][0]["text"] += " Unrelated."
                elif field == "now":
                    different[field] = "2027-01-13T11:01:00+05:30"
                else:
                    different[field] = "Another dealer"
                rejected = await restarted.post("/process", json=different)
                assert rejected.status_code == 409 and "different content" in rejected.json()["detail"]
            assert saved == stored_row(source["thread_id"])
            assert (desk.reads, desk.writes) == calls
            assert saved["fingerprint"] == fingerprint(source)
            assert saved["status"] == handling and saved["reviewed"] == 1
            provider.extract.assert_awaited_once()
            assert len(desk.writes) == len(server.TICKETS) == 1
            assert server.SLOTS["S0114M"]["booked"] == before + 1
    asyncio.run(check())


@pytest.mark.parametrize("different", [False, True])
def test_overlapping_submissions(server, different):
    async def check():
        source = thread()
        other = deepcopy(source)
        if different:
            other["messages"][0]["text"] = "I have an insurance question."
        entered, release = asyncio.Event(), asyncio.Event()
        provider = counted_provider()
        extract = provider.extract

        async def blocked(*args, **kwargs):
            entered.set()
            await release.wait()
            return await extract(*args, **kwargs)

        provider.extract = blocked
        desk = Dealership(server)
        before = server.SLOTS["S0114M"]["booked"]
        async with running(desk, provider) as client:
            winner = asyncio.create_task(client.post("/process", json=source))
            await asyncio.wait_for(entered.wait(), 3)
            second = asyncio.create_task(client.post("/process", json=other))
            try:
                if different:
                    assert (await asyncio.wait_for(second, 3)).status_code == 409
                    assert not desk.reads and not desk.writes
                else:
                    await asyncio.sleep(0.1)
                    assert not second.done()
            finally:
                release.set()
            original, duplicate = await asyncio.gather(winner, second)
            assert original.status_code == 200
            if not different:
                assert duplicate.status_code == 200 and duplicate.json() == original.json()
                assert duplicate.headers["X-Idempotent-Replay"] == "true"
            assert json.loads(stored_row(source["thread_id"])["thread"]) == source
            assert len((await client.get("/api/advisor/requests")).json()) == 1
            extract.assert_awaited_once()
            assert len(desk.writes) == len(server.TICKETS) == 1
            assert server.SLOTS["S0114M"]["booked"] == before + 1
    asyncio.run(check())


@pytest.mark.parametrize("fault", ["after", "lost", "always_after"])
def test_http_recovery_uses_saved_plan_and_stable_key(server, fault):
    async def check():
        desk, provider = Dealership(server, fault), counted_provider()
        source = thread()
        before = server.SLOTS["S0114M"]["booked"]
        async with running(desk, provider) as client:
            first = await client.post("/process", json=source)
            reads = list(desk.reads)
            if fault == "always_after":
                assert first.status_code == 503 and first.headers["Retry-After"] == "1"
                assert (await client.get("/api/advisor/requests")).json() == []
                conflict = await client.post("/process", json={**source, "dealership": "Elsewhere"})
                assert conflict.status_code == 409 and len(desk.writes) == 3
            else:
                assert first.status_code == 200 and len(desk.writes) == 2

        desk.fault = None
        async with running(desk, provider) as restarted:
            confirmed = await restarted.post("/process", json=source)
            assert confirmed.status_code == 200
            assert confirmed.json()["booking"] == {"status":"booked","ticket_id":"T00001","slot_id":"S0114M"}
            last = await restarted.post("/process", json=source)
            assert last.json() == confirmed.json() and last.headers["X-Idempotent-Replay"] == "true"
            assert len(desk.writes) == (4 if fault == "always_after" else 2)
            assert all(write == desk.writes[0] for write in desk.writes)
            assert desk.writes[0][0] == ticket_key(source["thread_id"])
            assert reads == desk.reads and len(server.TICKETS) == 1
            assert server.SLOTS["S0114M"]["booked"] == before + 1
            provider.extract.assert_awaited_once()
    asyncio.run(check())


@pytest.mark.parametrize("problem", ["missing_id", "empty_id", "blank_id", "bad_type", "duplicate_message",
                                    "invalid_timestamp", "malformed_message", "invalid_structure"])
def test_validation_precedes_claim_and_side_effects(server, problem):
    async def check():
        source = thread()
        if problem == "missing_id":
            del source["thread_id"]
        elif problem in ("empty_id","blank_id","bad_type"):
            source["thread_id"] = {"empty_id":"", "blank_id":"  ", "bad_type":100}[problem]
        elif problem == "duplicate_message":
            source["messages"].append(deepcopy(source["messages"][0]))
        elif problem == "invalid_timestamp":
            source["messages"][0]["ts"] = "2027-02-30T09:00:00+05:30"
        elif problem == "malformed_message":
            del source["messages"][0]["sender"]
        else:
            source["messages"] = {}
        desk, provider = Dealership(server), counted_provider()
        async with running(desk,provider) as client:
            response = await client.post("/process", json=source)
            assert response.status_code == 422
            assert "thread" in response.json()["detail"] or "messages" in response.json()["detail"]
            with closing(app.state.advisor.connect()) as db:
                assert db.execute("SELECT count(*) FROM pending_submissions").fetchone()[0] == 0
            provider.extract.assert_not_awaited()
            assert not desk.reads and not desk.writes
    asyncio.run(check())


def test_array_order_is_significant():
    source = thread(message("First"),message("Second",2))
    assert fingerprint(source) != fingerprint({**source, "messages": list(reversed(source["messages"]))})


def test_backfill_legacy_database_replays_without_touching_state(tmp_path):
    source = thread()
    _, ticket = captured("D001")
    ticket["thread_id"] = source["thread_id"]
    dbpath = tmp_path/"legacy.sqlite3"
    with closing(sqlite3.connect(dbpath)) as db, db:
        db.execute("""CREATE TABLE requests (id INTEGER PRIMARY KEY, thread_id TEXT NOT NULL UNIQUE,
            thread TEXT NOT NULL, ticket TEXT NOT NULL, overview TEXT NOT NULL, activity TEXT NOT NULL,
            status TEXT NOT NULL, reviewed INTEGER NOT NULL, version INTEGER NOT NULL)""")
        db.execute("INSERT INTO requests VALUES(1,?,?,?,'{}','old activity','resolved',1,8)",
                   (source["thread_id"], json.dumps(source), json.dumps(ticket)))
        original = db.execute("SELECT * FROM requests").fetchone()
    store = AdvisorStore(dbpath)
    store.initialize()
    store.initialize()
    result = store.claim(source["thread_id"],fingerprint(source))
    assert result.ticket == ticket and result.usage_status == "unknown"
    with closing(store.connect()) as db:
        row = db.execute("SELECT * FROM requests").fetchone()
        assert tuple(row)[:len(original)] == original


def test_lowercase_rfc3339_and_literal_ids_are_preserved(server):
    async def check():
        source = thread(tid="  केस / α  ")
        source["now"] = "2027-01-13t05:30:00z"
        source["messages"][0]["ts"] = source["now"]
        async with running(Dealership(server), counted_provider()) as client:
            response = await client.post("/process", json=source)
            assert response.status_code == 200 and response.json()["thread_id"] == source["thread_id"]
            assert json.loads(stored_row(source["thread_id"])["thread"]) == source
    asyncio.run(check())


def test_sqlite_blocks_legacy_overwrite_and_missing_fingerprint(tmp_path):
    store = AdvisorStore(tmp_path / "protected.sqlite3")
    store.initialize()
    source, ticket = captured("D001")
    digest = fingerprint(source)
    store.claim(source["thread_id"],digest)
    store.complete(source,digest,ticket,None,"partial")
    with closing(store.connect()) as db:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            db.execute("UPDATE requests SET ticket='{}' WHERE thread_id=?", (source["thread_id"],))
        with pytest.raises(sqlite3.IntegrityError, match="fingerprint"):
            db.execute("INSERT INTO requests(thread_id,thread,ticket,overview,activity) VALUES('new','{}','{}','{}','now')")
    assert store.claim(source["thread_id"],digest).ticket == ticket


def test_slot_conflict_then_lost_open_ticket_reuses_open_plan(server):
    async def check():
        desk, provider = Dealership(server, "conflict"), counted_provider()
        dispatch = desk.dispatch

        async def lose_open_receipts(request):
            if request.url.path == "/create_ticket" and json.loads(request.content)["slot_id"] is None:
                request.headers["X-Test-Force-Fail"] = "after"
            return await dispatch(request)

        desk.dispatch = lose_open_receipts
        source = thread()
        async with running(desk, provider) as client:
            assert (await client.post("/process", json=source)).status_code == 503
        assert len(server.TICKETS) == 1 and server.TICKETS[0]["slot_id"] is None
        # Even if capacity returns before the retry, the fallback decision must not turn into a booking.
        server.SLOTS["S0114M"]["booked"] -= 1
        capacity_before_retry = server.SLOTS["S0114M"]["booked"]
        reads = list(desk.reads)
        desk.dispatch = dispatch
        async with running(desk, provider) as restarted:
            recovered = await restarted.post("/process", json=source)
            assert recovered.status_code == 200
            assert recovered.json()["booking"] == {
                "status": "awaiting_customer", "ticket_id": "T00001", "slot_id": None,
            }
            assert desk.writes[0][1]["slot_id"] == "S0114M"
            assert all(body["slot_id"] is None for _, body in desk.writes[1:])
            assert len({key for key, _ in desk.writes}) == len(server.TICKETS) == 1
            assert server.SLOTS["S0114M"]["booked"] == capacity_before_retry
            assert desk.reads == reads
            provider.extract.assert_awaited_once()
    asyncio.run(check())
