import json
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


from agent.tests.advisor_auth import authorized_client
from agent.api import app

from agent.advisor_store import AdvisorStore, timestamp
from agent.models import fingerprint
from demo.manual_thread import fresh_thread
from agent.tests.test_advisor import captured


def test_manual_payload_uses_current_clock_and_a_new_thread_id():
    thread, _ = captured("D001")
    recording = deepcopy(thread)
    before = datetime.now(timezone.utc)
    result = fresh_thread(thread, ZoneInfo("Asia/Kolkata"))
    now = datetime.fromisoformat(result["now"])
    assert before <= now <= datetime.now(timezone.utc)
    assert now.utcoffset() == timedelta(hours=5, minutes=30)
    assert max(timestamp(m["ts"]) for m in result["messages"]) == now
    old = [timestamp(m["ts"]) for m in thread["messages"]]
    new = [timestamp(m["ts"]) for m in result["messages"]]
    assert [t - old[0] for t in old] == [t - new[0] for t in new]
    assert thread == recording and result["thread_id"] != fresh_thread(thread, ZoneInfo("UTC"))["thread_id"]


def test_archive_overlay_only_matches_unmodified_imports(tmp_path):
    store = AdvisorStore(tmp_path/"advisor.sqlite3")
    root = Path(__file__).resolve().parents[2]
    store.initialize()
    changed, ticket = captured("D001")
    changed["messages"][-1]["text"] += " Additional question"
    digest = fingerprint(changed)
    store.claim(changed["thread_id"], digest)
    store.complete(changed, digest, ticket, None, "complete")
    store.initialize(root)
    with closing(store.connect()) as db, db:
        db.execute("DELETE FROM imports WHERE name='archive-calendar-1'")
        db.execute("UPDATE requests SET overview=json_remove(overview,'$.demo_calendar_offset_days')")
    store.initialize()
    rows = store.rows()
    assert not next(r for r in rows if r["thread_id"]=="D001").get("demo_calendar_offset_days")
    cutoff = datetime(2026,12,9,tzinfo=ZoneInfo("Asia/Kolkata"))
    for row in rows:
        if row["thread_id"] == "D001":
            continue
        original, _ = captured(row["thread_id"])
        detail = store.detail(row["id"])
        assert detail["messages"] == sorted(original["messages"],key=lambda m:timestamp(m["ts"]))
        delta = timedelta(days=row["demo_calendar_offset_days"])
        assert delta.days % 7 == 0
        assert all(timestamp(m["ts"])+delta < cutoff for m in detail["messages"])
        if row["requested_slot"]:
            assert datetime.fromisoformat(row["requested_slot"]["date"]).date()+delta < cutoff.date()


def test_fresh_manual_submission_keeps_supplied_clock(offline_dealership):
    source, _ = captured("D001")
    outgoing = fresh_thread(source, ZoneInfo("Asia/Kolkata"))
    with authorized_client(app) as client:
        response = client.post("/process", json=outgoing)
        assert response.status_code == 200 and response.json()["thread_id"] == outgoing["thread_id"]
        row, = client.get("/api/advisor/requests").json()
        assert not row.get("demo_calendar_offset_days")
        assert timestamp(row["last_activity"]) == timestamp(outgoing["now"])
        with closing(app.state.advisor.connect()) as db:
            stored = db.execute("SELECT thread FROM requests WHERE id=?", (row["id"],)).fetchone()
        assert json.loads(stored["thread"]) == outgoing
