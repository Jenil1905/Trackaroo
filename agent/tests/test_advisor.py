import json
import os
import sqlite3

import pytest
from contextlib import closing
from copy import deepcopy
from pathlib import Path


from agent.tests.advisor_auth import authorized_client
from agent.api import app
from agent.advisor_store import AdvisorStore, ThreadConflict
from agent.models import fingerprint, validate_thread, validate_ticket

ROOT = Path(__file__).resolve().parents[2]


def captured(tid):
    records = (ROOT / "ai-logs/06-live-predictions.jsonl").read_text().splitlines()
    ticket = next(r["output"] for r in map(json.loads, records) if r["thread_id"] == tid)
    thread = json.loads((ROOT / "dev/labelled/threads" / (tid + ".json")).read_text())
    return validate_thread(thread), validate_ticket(ticket)


def test_empty_queue_and_validation():
    with authorized_client(app) as c:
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
    with authorized_client(app) as c:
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


def test_process_replays_and_workflow_survives_restart(offline_dealership):
    thread,_ = captured("D001")
    with authorized_client(app) as c:
        assert c.post("/process", json=thread).status_code == 200
        row, = c.get("/api/advisor/requests").json()
        url = "/api/advisor/requests/"+str(row["id"])
        for action in ["in_progress", "follow_up", "review_booking", "resolved"]:
            d = c.patch(url,json={"action":action,"version":row["version"]})
            assert d.status_code == 200
            assert c.patch(url,json={"action":action,"version":row["version"]}).status_code == 409
            row = d.json()
        assert c.post("/process", json=thread).status_code == 200
    with authorized_client(app) as c:
        row, = c.get("/api/advisor/requests").json()
        assert row["status"] == "resolved" and row["booking_reviewed"]
        assert c.get(url).json()["messages"] == thread["messages"]
        assert c.get("/api/advisor/summary").json()["completed"] == 1


def test_older_or_newer_payload_cannot_replace_reviewed_record(tmp_path):
    store = AdvisorStore(tmp_path / "store.sqlite3")
    store.initialize()
    thread, ticket = captured("D001")
    digest = fingerprint(thread)
    store.claim(thread["thread_id"], digest)
    store.complete(thread, digest, ticket, None, "complete")
    row, = store.rows()
    reviewed = store.update(row["id"], row["version"], None)
    for year in ("2020", "2030"):
        changed = deepcopy(thread)
        changed["messages"][-1]["ts"] = year + "-01-01T08:00:00Z"
        with pytest.raises(ThreadConflict):
            store.claim(changed["thread_id"], fingerprint(changed))
        assert store.detail(row["id"]) == reviewed


def test_workspace_lifecycle_and_persisted_counts(monkeypatch):
    monkeypatch.setenv("ADVISOR_IMPORT_HISTORY", "1")
    endpoint = "/api/advisor/summary"
    params = {"workspace": "true", "bucket": "active"}
    with authorized_client(app) as client:
        first = client.get(endpoint, params=params).json()
        row = next(r for r in first["requests"] if r["booking"]["status"] == "awaiting_customer")
        row_id = row["id"]
        url = f"/api/advisor/requests/{row_id}"
        params["selected_id"] = row_id

        def update(action, version):
            response = client.patch(url, params=params, json={"action": action, "version": version})
            assert response.status_code == 200
            return response.json()

        for action in ["review_booking", "in_progress", "follow_up"]:
            snapshot = update(action, row["version"])
            current = next(r for r in snapshot["requests"] if r["id"] == row_id)
            assert current == {key: snapshot["detail"][key] for key in current}
            assert current["booking_reviewed"] and current["booking"] == row["booking"]
            assert current["version"] == row["version"] + 1
            assert current["status"] == (row["status"] if action == "review_booking" else action)
            row = current
        resolved = update("resolved", row["version"])
        assert row_id not in {r["id"] for r in resolved["requests"]}
        assert resolved["detail"]["id"] != row_id
        assert resolved["matched"] == first["matched"] - 1
        counts = resolved["summary"]
        assert counts["active"] == first["summary"]["active"] - 1
        assert counts["awaiting"] == first["summary"]["awaiting"] - 1
        assert counts["completed"] == 1
        assert counts["attention"] == snapshot["summary"]["attention"] - 1
        assert counts["opportunities"] == first["summary"]["opportunities"]

    with authorized_client(app) as client:
        for bucket in ("resolved", "all"):
            snapshot = client.get(endpoint, params={**params, "bucket": bucket}).json()
            assert snapshot["detail"]["id"] == row_id and snapshot["detail"]["booking_reviewed"]
            assert snapshot["detail"]["status"] == "resolved"
            assert snapshot["detail"]["booking"]["status"] == "awaiting_customer"
        assert client.patch(url, params=params, json={"action": "new", "version": row["version"]}).status_code == 409
        reopened = update("in_progress", snapshot["detail"]["version"])
        assert reopened["detail"]["id"] == row_id and reopened["detail"]["status"] == "in_progress"
        assert reopened["matched"] == first["matched"]
        assert reopened["summary"]["awaiting"] == first["summary"]["awaiting"]
        assert reopened["summary"]["completed"] == 0 and reopened["summary"]["in_progress"] == 1
        assert reopened["summary"]["follow_up"] == 0
        for bucket, count in [("active","active"), ("all","total"), ("new","new"), ("follow_up","follow_up"),
                              ("in_progress","in_progress"), ("awaiting","awaiting"), ("attention","attention"),
                              ("resolved","completed")]:
            view = client.get(endpoint, params={"workspace": "true", "bucket": bucket}).json()
            assert view["summary"][count] == len(view["requests"]) == view["matched"]
        sales = client.get(endpoint, params={"workspace": "true", "view": "sales"}).json()
        assert sales["matched"] == reopened["summary"]["opportunities"]
        assert client.get(endpoint, params={"workspace": "true","view": "sales","bucket": "active"}).status_code == 422
        assert client.get(endpoint, params={**params, "q": row["subject"]}).json()["detail"]["id"] == row_id


def test_final_result_cannot_be_replaced_even_with_same_fingerprint(tmp_path):
    store = AdvisorStore(tmp_path / "advisor.sqlite3")
    store.initialize()
    thread, ticket = captured("D001")
    digest = fingerprint(thread)
    store.claim(thread["thread_id"], digest)
    store.complete(thread, digest, ticket, None, "partial")
    row, = store.rows()
    saved = store.update(row["id"], row["version"], None)
    changed = deepcopy(ticket)
    changed["booking"]["ticket_id"] = "different"
    with pytest.raises(RuntimeError, match="Missing processing claim"):
        store.complete(thread, digest, changed, None, "complete")
    cached = store.claim(thread["thread_id"], digest)
    assert cached.ticket == ticket and cached.usage_status == "partial"
    assert store.detail(row["id"]) == saved


def test_summary_matches_sqlite_tickets(monkeypatch):
    monkeypatch.setenv("ADVISOR_IMPORT_HISTORY", "1")
    with authorized_client(app) as client:
        rows = client.get("/api/advisor/requests").json()
        for row, status in zip(rows, ("resolved", "resolved", "follow_up", "in_progress")):
            response = client.patch(f"/api/advisor/requests/{row['id']}",
                                    json={"version": row["version"], "action": status})
            assert response.status_code == 200
        with closing(sqlite3.connect(os.environ["ADVISOR_DB_PATH"])) as db:
            db.row_factory = sqlite3.Row
            counts = db.execute("""
                SELECT count(*) AS total, sum(status != 'resolved') AS active,
                    sum(status = 'resolved') AS completed, sum(status = 'new') AS new,
                    sum(status = 'in_progress') AS in_progress, sum(status = 'follow_up') AS follow_up,
                    sum(status != 'resolved' AND json_extract(ticket, '$.booking.status') = 'awaiting_customer') AS awaiting,
                    sum(status != 'resolved' AND (status = 'follow_up' OR json_extract(ticket, '$.needs_human')
                        OR json_extract(ticket, '$.mood') = 'angry'
                        OR json_extract(ticket, '$.escalation.reason') != 'none')) AS attention,
                    sum(json_extract(ticket, '$.sales_lead.interest') != 'none') AS opportunities
                FROM requests
            """).fetchone()
        summary = client.get("/api/advisor/summary").json()
        assert dict(counts) == {key: summary[key] for key in counts.keys()}
