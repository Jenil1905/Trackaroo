import asyncio
from datetime import date, datetime
from typing import Any

from .booking import BOOKING_INTENTS, consented_slot, final_cancellation
from .customers import resolve_customer
from .escalation import escalation
from .extraction import Understanding
from .tools import MockToolClient, ToolError, ToolStatus


async def finalize_ticket(thread: dict, ticket: dict, clues: Understanding | None, tools: MockToolClient) -> str | None:
    if final_cancellation(thread):
        ticket["intent"] = "cancel"
        if not clues or clues.fields["intent"] != "cancel":
            ticket["issue_category"] = "none"
    escalation(thread, ticket)
    asked = bool(clues and clues.slot_requested and ticket["intent"] in BOOKING_INTENTS)
    booking = ticket["booking"]
    booking["status"] = "awaiting_customer" if asked else "not_needed"
    if not asked:
        ticket["requested_slot"] = None
    name = None
    slot_id = None
    expected_slot_id = None
    try:
        # Reserve time for a keyed create even when a long thread has many distinct phone numbers.
        async with asyncio.timeout(30):
            name = await resolve_customer(tools, thread, ticket, clues.customer_name if clues else None)
            if asked and not ticket["needs_human"]:
                evidenced = consented_slot(thread, clues.consent_message_id)
                if evidenced and evidenced != ticket["requested_slot"]:
                    # Keep the customer's verifiable choice visible; disagreement requires review.
                    ticket["requested_slot"] = evidenced
                    ticket["needs_human"] = True
                elif evidenced:
                    day = date.fromisoformat(evidenced["date"])
                    if day >= datetime.fromisoformat(thread["now"]).date() and day.weekday() != 6:
                        view = await tools.slot_view(evidenced)
                        if view:
                            expected_slot_id = view["slot_id"]
                            if view["available"]:
                                slot_id = expected_slot_id
    except (TimeoutError, ToolError):
        ticket["needs_human"] = True

    body: dict[str, Any] = {
        "thread_id": thread["thread_id"], "customer_id": ticket["customer_id"], "intent": ticket["intent"],
        "slot_id": slot_id, "summary": f"{ticket['intent']} ({ticket['issue_category']})",
        "escalate": ticket["escalation"]["escalate"],
    }
    try:
        try:
            receipt = await tools.create_ticket(body)
        except ToolStatus as exc:
            if slot_id is None or exc.status not in (404, 409):
                raise
            # The mock explicitly rejected this slot before committing. Keep the same thread key.
            receipt = await tools.create_ticket({**body, "slot_id": None})
    except ToolError:
        # The service could already have committed. A later submission will use the same key.
        ticket["needs_human"] = True
        return name

    booking["ticket_id"] = receipt["ticket_id"]
    booking["slot_id"] = receipt["slot_id"]
    if receipt.get("idempotent_replay") and slot_id and not receipt["slot_id"]:
        ticket["needs_human"] = True
    if receipt["slot_id"]:
        booking["status"] = "booked"
        if receipt["slot_id"] != expected_slot_id:
            ticket["needs_human"] = True
    return name
