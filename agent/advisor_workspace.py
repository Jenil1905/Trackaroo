"""Queue membership and counts share the same persisted row projection."""

import re
from collections import Counter
from dataclasses import dataclass

REQUEST_LABELS = {
    "service_booking": "Service appointment",
    "reschedule": "Change an appointment",
    "cancel": "Cancel an appointment",
    "pickup_drop": "Pickup or drop-off",
    "complaint": "Service complaint",
    "insurance_renewal": "Insurance renewal",
    "payment_query": "Payment question",
    "status_query": "Service update",
    "other": "General enquiry",
    "periodic_service": "Routine service",
    "brakes": "Brakes",
    "ac": "Air conditioning",
    "engine": "Engine",
    "electrical": "Electrical",
    "battery": "Battery",
    "tyres": "Tyres & alignment",
    "body_paint": "Body & paint",
    "noise_vibration": "Noise or vibration",
    "none": "No repair reported",
}


@dataclass(frozen=True)
class QueueView:
    view: str
    bucket: str
    search: str
    selected_id: int | None


def awaiting(row: dict) -> bool:
    return row["status"] != "resolved" and row["booking"]["status"] == "awaiting_customer"


def summary(rows: list[dict]) -> dict:
    statuses = Counter(row["status"] for row in rows)
    return {
        "total": len(rows), "active": len(rows) - statuses["resolved"], "completed": statuses["resolved"],
        "new": statuses["new"], "in_progress": statuses["in_progress"], "follow_up": statuses["follow_up"],
        "awaiting": sum(map(awaiting, rows)), "attention": sum(r["attention"] for r in rows),
        "opportunities": sum(r["opportunity"] != "none" for r in rows),
        "dealerships": sorted({r["dealership"] for r in rows if r["dealership"]}),
    }


def member(row: dict, view: QueueView) -> bool:
    if view.view == "sales":
        return row["opportunity"] != "none" and view.bucket in ("all", row["opportunity"])
    if view.view == "attention" and not row["attention"]:
        return False
    if view.bucket == "all":
        return True
    if view.bucket == "active":
        return row["status"] != "resolved"
    if view.bucket == "awaiting":
        return awaiting(row)
    if view.bucket == "attention":
        return row["attention"]
    return row["status"] == view.bucket


def filtered(rows: list[dict], view: QueueView) -> list[dict]:
    term = view.search.strip().casefold()
    compact = re.sub(r"[\s()-]", "", term)

    def matches(row: dict) -> bool:
        if not term:
            return True
        plate, phone = row["vehicle"]["reg_number"] or "", row["phone"] or ""
        fields = [row["name"], phone, plate, row["vehicle"]["model"], row["thread_id"],
                  row["booking"]["ticket_id"], row["subject"], row["issue"], row["request_type"]]
        words = " ".join(str(v) for v in fields if v).replace("_", " ").casefold()
        return term in words or bool(compact and any(
            compact in re.sub(r"[\s()-]", "", value.casefold()) for value in (phone, plate)
        ))

    return [row for row in rows if member(row, view) and matches(row)]
