"""Seed a brand-new preview database with fictional, phone-free rows for product photography."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from agent.advisor_store import AdvisorStore
from agent.models import fingerprint, validate_thread, validate_ticket
from agent.orchestration import abstention


def create(path: Path) -> None:
    path.touch(exist_ok=False)
    store = AdvisorStore(path)
    store.initialize()
    now = datetime.now(ZoneInfo("Asia/Kolkata")).replace(second=0, microsecond=0)
    cases = [
        ("Brake inspection", "Hatchback", "complaint", "brakes", "The brakes feel unsafe. Can you arrange an inspection?"),
        ("Exchange enquiry", "Sedan", "other", "none", "Purani gaadi exchange karni hai. Kaun se options hain?"),
        ("Routine service", "Compact SUV", "service_booking", "periodic_service", "Please reserve a morning appointment for my regular service."),
        ("Insurance renewal", "Crossover", "insurance_renewal", "none", "Could you send a renewal quote for my insurance?"),
    ]
    for i, (name, vehicle, intent, issue, words) in enumerate(cases):
        stamp = (now - timedelta(minutes=18*i)).isoformat()
        thread = validate_thread({"thread_id": f"PREVIEW-{i+1}", "dealership": "Demo Motors", "now": stamp,
                                  "messages": [{"sender": "customer", "phone": "", "ts": stamp,
                                                "type": "text", "channel": "whatsapp", "id": "m1", "text": words}]})
        ticket = abstention(thread)
        ticket.update(intent=intent, issue_category=issue, needs_human=False, vehicle={"model": vehicle, "reg_number": None})
        ticket["booking"]["ticket_id"] = f"PREVIEW-T{i+1}"
        if i == 0:
            ticket.update(urgency="high", escalation={"escalate": True, "reason": "safety_risk"})
            ticket["booking"]["status"] = "awaiting_customer"
        if i == 1:
            ticket["sales_lead"] = {"is_lead": True, "interest": "exchange", "evidence": [words]}
        if i == 2:
            ticket["requested_slot"] = {"date": (now + timedelta(days=1)).date().isoformat(), "window": "morning"}
            ticket["booking"].update(status="booked", slot_id="PREVIEW-AM")
        digest = fingerprint(thread)
        store.claim(thread["thread_id"], digest)
        store.complete(thread, digest, validate_ticket(ticket), "Demo · " + name, "unknown")
    row = next(r for r in store.rows() if r["thread_id"] == "PREVIEW-1")
    store.update(row["id"], row["version"], "in_progress")


if __name__ == "__main__":
    create(Path(sys.argv[1]))
