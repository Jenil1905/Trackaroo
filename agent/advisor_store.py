"""Durable conversations and advisor-owned workflow, separate from the ticket contract."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .models import validate_thread, validate_ticket


def timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def overview(thread: dict, ticket: dict, name: str | None) -> dict:
    messages = sorted(thread["messages"], key=lambda m: timestamp(m["ts"]))
    customer = next((m for m in reversed(messages) if m["sender"] == "customer"), None)
    return {
        "thread_id": thread["thread_id"], "dealership": thread["dealership"],
        "customer_id": ticket["customer_id"], "name": name, "phone": customer["phone"] if customer else None,
        "vehicle": ticket["vehicle"], "request_type": ticket["intent"], "issue": ticket["issue_category"],
        "urgency": ticket["urgency"], "booking": ticket["booking"], "requested_slot": ticket["requested_slot"],
        "review_needed": ticket["needs_human"], "attention_reason": ticket["escalation"]["reason"],
        "angry": ticket["mood"] == "angry", "opportunity": ticket["sales_lead"]["interest"],
        "last_activity": timestamp(messages[-1]["ts"]).isoformat(), "channel": messages[-1]["channel"],
    }


def needs_attention(row: dict) -> bool:
    return row["status"] != "resolved" and (
        row["status"] == "follow_up" or row["review_needed"] or row["angry"] or row["attention_reason"] != "none"
    )


class AdvisorStore:
    def __init__(self, path: Path):
        self.path = path

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def initialize(self, history: Path | None = None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY, thread_id TEXT NOT NULL UNIQUE,
                    thread TEXT NOT NULL, ticket TEXT NOT NULL, overview TEXT NOT NULL,
                    activity TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new',
                    reviewed INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1
                );
                CREATE INDEX IF NOT EXISTS recent_requests ON requests(activity DESC, id DESC);
                CREATE TABLE IF NOT EXISTS imports (name TEXT PRIMARY KEY);
            """)
            if history:
                db.execute("BEGIN IMMEDIATE")
                if not db.execute("SELECT 1 FROM imports WHERE name='evaluation-06'").fetchone():
                    self.import_history(db, history)
                    db.execute("INSERT INTO imports VALUES ('evaluation-06')")

    def import_history(self, db: sqlite3.Connection, root: Path) -> None:
        registry = json.loads((root / "mock-tools/data/customers.json").read_text())
        names = {c["customer_id"]: c["name"] for c in registry}
        for line in (root / "ai-logs/06-live-predictions.jsonl").read_text().splitlines():
            record = json.loads(line)
            ticket = validate_ticket(record["output"])
            tid = record["thread_id"]
            thread = validate_thread(json.loads((root / "dev/labelled/threads" / (tid + ".json")).read_text()))
            if record["http_status"] != 200 or tid != thread["thread_id"] or tid != ticket["thread_id"]:
                raise ValueError("Inconsistent evaluation record")
            self.write(db, thread, ticket, names.get(ticket["customer_id"]), historical=True)

    @staticmethod
    def write(db: sqlite3.Connection, thread: dict, ticket: dict, name: str | None, historical: bool) -> None:
        info = overview(thread, ticket, name)
        query = """INSERT INTO requests(thread_id,thread,ticket,overview,activity) VALUES(?,?,?,?,?)
                   ON CONFLICT(thread_id) """
        if historical:
            query += "DO NOTHING"
        else:
            query += """DO UPDATE SET thread=excluded.thread, ticket=excluded.ticket,
                       overview=excluded.overview, activity=excluded.activity, version=requests.version+1,
                       reviewed=CASE WHEN json_extract(requests.ticket,'$.booking') IS json_extract(excluded.ticket,'$.booking')
                                  AND json_extract(requests.ticket,'$.requested_slot') IS json_extract(excluded.ticket,'$.requested_slot')
                                  THEN requests.reviewed ELSE 0 END
                       WHERE excluded.activity >= requests.activity"""
        db.execute(query, (thread["thread_id"], json.dumps(thread), json.dumps(ticket, sort_keys=True),
                           json.dumps(info), info["last_activity"]))

    def save(self, thread: dict, ticket: dict, name: str | None) -> None:
        with closing(self.connect()) as db, db:
            self.write(db, thread, ticket, name, historical=False)

    @staticmethod
    def row(record: sqlite3.Row) -> dict:
        row = {**json.loads(record["overview"]), "id": record["id"], "status": record["status"],
               "version": record["version"], "booking_reviewed": bool(record["reviewed"])}
        row["attention"] = needs_attention(row)
        return row

    def rows(self) -> list[dict]:
        with closing(self.connect()) as db:
            return [self.row(r) for r in db.execute(
                "SELECT id,status,version,reviewed,overview FROM requests ORDER BY activity DESC,id DESC"
            )]

    def detail(self, request_id: int) -> dict | None:
        with closing(self.connect()) as db:
            record = db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
            if record is None:
                return None
            thread, ticket = json.loads(record["thread"]), json.loads(record["ticket"])
            return {**self.row(record), "messages": sorted(thread["messages"], key=lambda m: timestamp(m["ts"])),
                    "evidence": ticket["sales_lead"]["evidence"]}

    def update(self, request_id: int, version: int, status: str | None) -> str:
        with closing(self.connect()) as db, db:
            if status is None:
                changed = db.execute("UPDATE requests SET reviewed=1,version=version+1 WHERE id=? AND version=?",
                                     (request_id, version))
            else:
                changed = db.execute("UPDATE requests SET status=?,version=version+1 WHERE id=? AND version=?",
                                     (status, request_id, version))
            if changed.rowcount:
                return "saved"
            exists = db.execute("SELECT 1 FROM requests WHERE id=?", (request_id,)).fetchone()
            return "conflict" if exists else "missing"
