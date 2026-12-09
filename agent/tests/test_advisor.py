import json
from copy import deepcopy
from pathlib import Path

from fastapi.testclient import TestClient

from agent.api import app
from agent.advisor_store import AdvisorStore
from agent.models import validate_thread, validate_ticket

ROOT = Path(__file__).resolve().parents[2]


def captured(tid):
    records = (ROOT / "ai-logs/06-live-predictions.jsonl").read_text().splitlines()
    ticket = next(r["output"] for r in map(json.loads, records) if r["thread_id"] == tid)
    thread = json.loads((ROOT / "dev/labelled/threads" / (tid + ".json")).read_text())
    return validate_thread(thread), validate_ticket(ticket)


def test_empty_queue_and_validation():
    with TestClient(app) as c:
        assert c.get("/app").status_code == 200
        assert "Request queue" in c.get("/app").text
        assert c.get("/api/advisor/requests").json() == []
        assert c.get("/api/advisor/summary").json()["total"] == 0
        assert c.get("/api/advisor/requests/1").status_code == 404
        for payload in [{"action": "book", "version": 1}, {"action": "new", "version": True},
                        {"action": "resolved", "version": 0}, {"action": "resolved", "version": 1, "ticket": {}}]:
            assert c.patch("/api/advisor/requests/1", json=payload).status_code == 422
        assert c.patch("/api/advisor/requests/1", json={"action":"new","version":1}).status_code == 404


def test_archive_names_evidence_booking_and_chronology(monkeypatch):
    monkeypatch.setenv("ADVISOR_IMPORT_HISTORY", "1")
    with TestClient(app) as c:
        rows = c.get("/api/advisor/requests").json()
        assert len({r["thread_id"] for r in rows}) == len(rows) == 60
        assert len({r["id"] for r in rows}) == 60
        assert [r["last_activity"] for r in rows] == sorted((r["last_activity"] for r in rows), reverse=True)
        assert c.get("/api/advisor/summary").json()["opportunities"] == 10
        registry = {r["customer_id"]:r["name"] for r in json.loads((ROOT/"mock-tools/data/customers.json").read_text())}
        for r in rows:
            assert r["name"] == registry.get(r["customer_id"])
        row = next(r for r in rows if r["thread_id"] == "D032")
        detail = c.get("/api/advisor/requests/"+str(row["id"])).json()
        thread,ticket = captured("D032")
        assert detail["vehicle"] == ticket["vehicle"] and detail["booking"] == ticket["booking"]
        assert detail["evidence"] == ticket["sales_lead"]["evidence"] and detail["evidence"]
        assert detail["messages"] == thread["messages"]


def test_process_upserts_and_workflow_survives_restart(offline_dealership):
    thread,_ = captured("D001")
    with TestClient(app) as c:
        assert c.post("/process", json=thread).status_code == 200
        row, = c.get("/api/advisor/requests").json()
        url = "/api/advisor/requests/"+str(row["id"])
        for action in ["in_progress", "follow_up", "review_booking", "resolved"]:
            d = c.patch(url,json={"action":action,"version":row["version"]})
            assert d.status_code == 200
            assert c.patch(url,json={"action":action,"version":row["version"]}).status_code == 409
            row = d.json()
        assert c.post("/process", json=thread).status_code == 200
    with TestClient(app) as c:
        row, = c.get("/api/advisor/requests").json()
        assert row["status"] == "resolved" and row["booking_reviewed"]
        assert c.get(url).json()["messages"] == thread["messages"]
        assert c.get("/api/advisor/summary").json()["completed"] == 1


def test_changed_booking_invalidates_review_and_older_thread_cannot_overwrite(tmp_path):
    store = AdvisorStore(tmp_path/"store.sqlite3")
    store.initialize()
    thread,ticket = captured("D001")
    store.save(thread,ticket,None)
    row, = store.rows()
    assert store.update(row["id"],row["version"],None) == "saved"
    changed = deepcopy(ticket)
    changed["requested_slot"]["window"] = "evening"
    store.save(thread,changed,None)
    assert not store.rows()[0]["booking_reviewed"]
    old = deepcopy(thread)
    for m in old["messages"]:
        m["ts"] = "2020-01-01T08:00:00Z"
    store.save(old,ticket,None)
    assert store.rows()[0]["requested_slot"] == changed["requested_slot"]
