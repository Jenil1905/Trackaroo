"""Durable conversations and advisor-owned workflow, separate from the ticket contract."""

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .advisor_workspace import REQUEST_LABELS, QueueView, filtered, summary
from .models import fingerprint, parse_timestamp, validate_thread, validate_ticket


# Shift only the captured January archive by whole weeks; its last requested date then falls on Dec 8.
ARCHIVE_SHIFT_DAYS = -49


def timestamp(value: str) -> datetime:
    return parse_timestamp(value).astimezone(timezone.utc)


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


class ThreadConflict(Exception):
    """The thread ID belongs to another validated payload."""


class LegacyTicketUnconfirmed(Exception):
    """A saved advisor request lacks a confirmed dealership ticket receipt."""


@dataclass
class Submission:
    ticket: dict | None
    plan: dict | None
    usage_status: str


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
            db.execute("BEGIN IMMEDIATE")
            # Migrate old volumes in place, before imports or /process can see a partial backfill.
            columns = {r["name"] for r in db.execute("PRAGMA table_xinfo(requests)")}
            if "fingerprint" not in columns:
                db.execute("ALTER TABLE requests ADD COLUMN fingerprint TEXT NOT NULL DEFAULT ''")
                for row in db.execute("SELECT id,thread FROM requests"):
                    db.execute("UPDATE requests SET fingerprint=? WHERE id=?",
                               (fingerprint(json.loads(row["thread"])), row["id"]))
            if "usage_status" not in columns:
                db.execute("ALTER TABLE requests ADD COLUMN usage_status TEXT NOT NULL DEFAULT 'unknown'")
            if "ticket_receipt_missing" not in columns:
                # Every historical HTTP writer with advisor persistence attempted create_ticket.
                # Extraction-only results and pre-dispatch plans never lived in this table.
                db.execute("""ALTER TABLE requests ADD COLUMN ticket_receipt_missing INTEGER
                    GENERATED ALWAYS AS (NULLIF(json_extract(ticket, '$.booking.ticket_id'), '') IS NULL) VIRTUAL""")
            db.execute("""CREATE TABLE IF NOT EXISTS pending_submissions (
                thread_id TEXT PRIMARY KEY NOT NULL, fingerprint TEXT NOT NULL, plan TEXT,
                usage_status TEXT NOT NULL DEFAULT 'unknown')""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS protect_processed_request
                BEFORE UPDATE OF thread_id,thread,ticket,activity,fingerprint,usage_status ON requests
                BEGIN SELECT RAISE(ABORT, 'processed request is immutable'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS require_request_fingerprint BEFORE INSERT ON requests
                WHEN length(NEW.fingerprint) != 64
                BEGIN SELECT RAISE(ABORT, 'missing request fingerprint'); END""")
            imported = db.execute("SELECT 1 FROM imports WHERE name='evaluation-06'").fetchone()
            if not imported:
                if history is None:
                    return
                self.import_history(db, history)
                db.execute("INSERT INTO imports VALUES ('evaluation-06')")
            elif db.execute("SELECT 1 FROM imports WHERE name='archive-calendar-1'").fetchone():
                return
            else:
                # An old volume may disable future imports while keeping its existing archive.
                archive = history or Path(__file__).resolve().parents[1]
                self.import_history(db, archive, identify_existing=True)
            db.execute("INSERT INTO imports VALUES ('archive-calendar-1')")

    def import_history(self, db: sqlite3.Connection, root: Path, identify_existing: bool = False) -> None:
        registry = json.loads((root / "mock-tools/data/customers.json").read_text())
        names = {c["customer_id"]: c["name"] for c in registry}
        for line in (root / "ai-logs/06-live-predictions.jsonl").read_text().splitlines():
            record = json.loads(line)
            ticket = validate_ticket(record["output"])
            tid = record["thread_id"]
            thread = validate_thread(json.loads((root / "dev/labelled/threads" / (tid + ".json")).read_text()))
            if record["http_status"] != 200 or tid != thread["thread_id"] or tid != ticket["thread_id"]:
                raise ValueError("Inconsistent evaluation record")
            if identify_existing:
                # Legacy imports have no provenance flag. Compare both original payloads, never just the ID.
                old = db.execute("SELECT thread, ticket FROM requests WHERE thread_id=?", (tid,)).fetchone()
                if old and json.loads(old["thread"]) == thread and json.loads(old["ticket"]) == ticket:
                    db.execute("UPDATE requests SET overview=json_set(overview, '$.demo_calendar_offset_days', ?)"
                               " WHERE thread_id=?", (ARCHIVE_SHIFT_DAYS, tid))
            else:
                if not db.execute("SELECT 1 FROM pending_submissions WHERE thread_id=?", (tid,)).fetchone():
                    self._insert(db, thread, ticket, names.get(ticket["customer_id"]), fingerprint(thread),
                                 record.get("usage_metadata", "unknown"), historical=True)

    @staticmethod
    def _insert(db: sqlite3.Connection, thread: dict, ticket: dict, name: str | None,
                digest: str, usage_status: str, historical: bool = False) -> None:
        info = overview(thread, ticket, name)
        query = """INSERT INTO requests(thread_id,thread,ticket,overview,activity,fingerprint,usage_status)
                   VALUES(?,?,?,?,?,?,?)"""
        if historical:
            info["demo_calendar_offset_days"] = ARCHIVE_SHIFT_DAYS
            query += " ON CONFLICT(thread_id) DO NOTHING"
        db.execute(query, (thread["thread_id"], json.dumps(thread), json.dumps(ticket),
                           json.dumps(info), info["last_activity"], digest, usage_status))

    def claim(self, thread_id: str, digest: str) -> Submission:
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT fingerprint,ticket,usage_status,ticket_receipt_missing FROM requests WHERE thread_id=?",
                             (thread_id,)).fetchone()
            if row:
                if row["fingerprint"] != digest:
                    raise ThreadConflict
                if row["ticket_receipt_missing"]:
                    raise LegacyTicketUnconfirmed
                return Submission(json.loads(row["ticket"]), None, row["usage_status"])
            row = db.execute("SELECT fingerprint,plan,usage_status FROM pending_submissions WHERE thread_id=?",
                             (thread_id,)).fetchone()
            if row:
                if row["fingerprint"] != digest:
                    raise ThreadConflict
                return Submission(None, json.loads(row["plan"]) if row["plan"] else None, row["usage_status"])
            db.execute("INSERT INTO pending_submissions(thread_id,fingerprint) VALUES(?,?)", (thread_id,digest))
            return Submission(None, None, "unknown")

    def checkpoint(self, thread_id: str, digest: str, plan: dict, usage_status: str) -> None:
        with closing(self.connect()) as db, db:
            count = db.execute("UPDATE pending_submissions SET plan=?,usage_status=? WHERE thread_id=? AND fingerprint=?",
                               (json.dumps(plan), usage_status, thread_id, digest)).rowcount
            if count != 1:
                raise RuntimeError("Missing processing claim")

    def complete(self, thread: dict, digest: str, ticket: dict, name: str | None, usage_status: str) -> None:
        with closing(self.connect()) as db, db:
            count = db.execute("DELETE FROM pending_submissions WHERE thread_id=? AND fingerprint=?",
                               (thread["thread_id"], digest)).rowcount
            if count != 1:
                raise RuntimeError("Missing processing claim")
            self._insert(db, thread, ticket, name, digest, usage_status)

    @staticmethod
    def row(record: sqlite3.Row) -> dict:
        row = {**json.loads(record["overview"]), "id": record["id"], "status": record["status"],
               "version": record["version"], "booking_reviewed": bool(record["reviewed"])}
        row["request_label"] = REQUEST_LABELS.get(row["request_type"], row["request_type"])
        row["issue_label"] = "Other repair" if row["issue"] == "other" else REQUEST_LABELS.get(row["issue"], row["issue"])
        row["subject"] = row["request_label"]
        if row["issue"] not in ("none", "other"):
            row["subject"] = f"{row['issue_label']} · {row['request_label']}"
        row["attention"] = needs_attention(row)
        return row

    def _rows(self, db: sqlite3.Connection) -> list[dict]:
        return [self.row(r) for r in db.execute(
            "SELECT id,status,version,reviewed,overview FROM requests ORDER BY activity DESC,id DESC"
        )]

    def rows(self) -> list[dict]:
        with closing(self.connect()) as db:
            return self._rows(db)

    def _detail(self, db: sqlite3.Connection, request_id: int) -> dict | None:
        record = db.execute("SELECT * FROM requests WHERE id=?", (request_id,)).fetchone()
        if record is None:
            return None
        thread, ticket = json.loads(record["thread"]), json.loads(record["ticket"])
        return {**self.row(record), "messages": sorted(thread["messages"], key=lambda m: timestamp(m["ts"])),
                "evidence": ticket["sales_lead"]["evidence"]}

    def detail(self, request_id: int) -> dict | None:
        with closing(self.connect()) as db:
            return self._detail(db, request_id)

    def _workspace(self, db: sqlite3.Connection, view: QueueView) -> dict:
        rows = self._rows(db)
        visible = filtered(rows, view)
        visible.sort(key=lambda r: timestamp(r["last_activity"]) + timedelta(days=r.get("demo_calendar_offset_days", 0)),
                     reverse=True)
        selected = next((r for r in visible if r["id"] == view.selected_id), None)
        if selected is None and visible:
            selected = visible[0]
        return {"summary": summary(rows), "requests": visible, "matched": len(visible),
                "detail": self._detail(db, selected["id"]) if selected else None}

    def workspace(self, view: QueueView) -> dict:
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            return self._workspace(db, view)

    def update(self, request_id: int, version: int, status: str | None, view: QueueView | None = None) -> dict | str:
        with closing(self.connect()) as db, db:
            if status is None:
                changed = db.execute("UPDATE requests SET reviewed=1,version=version+1 WHERE id=? AND version=?",
                                     (request_id, version))
            else:
                changed = db.execute("UPDATE requests SET status=?,version=version+1 WHERE id=? AND version=?",
                                     (status, request_id, version))
            if changed.rowcount:
                # The context commits before this response can leave the route.
                return self._workspace(db, view) if view else self._detail(db, request_id)
            exists = db.execute("SELECT 1 FROM requests WHERE id=?", (request_id,)).fetchone()
            return "conflict" if exists else "missing"
