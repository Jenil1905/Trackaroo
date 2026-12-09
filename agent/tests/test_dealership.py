import asyncio
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import httpx
import pytest

from agent.tests.advisor_auth import credentials
from agent.api import app
from agent.booking import dates_in
from agent.llm import AttemptUsage
from agent.orchestration import ThreadUsage, process_thread
from agent.tools import MockToolClient, ticket_key


def message(text, number=1, sender="customer", phone="+917232425978", kind="text"):
    return {"id": f"m{number}", "sender": sender, "text": text, "type": kind, "phone": phone,
            "ts": f"2027-01-13T10:{number:02}:00+05:30", "channel": "whatsapp" if number == 1 else "sms"}


def thread(*messages, tid="test-α"):
    return {"thread_id": tid, "dealership": "Sharma Motors", "now": "2027-01-13T11:00:00+05:30",
            "messages": list(messages or [message("Please book service tomorrow morning.")])}


def fields(**changes):
    return {
        "intent": "service_booking", "vehicle": {"model": None, "reg_number": None},
        "issue_category": "periodic_service", "urgency": "high", "mood": "neutral",
        "requested_slot": {"date": "2027-01-14", "window": "morning"},
        "slot_requested": True, "consent_message_id": "m1", "customer_name": None,
        "escalation": {"escalate": False, "reason": "none"},
        "sales_lead": {"is_lead": False, "interest": "none", "evidence": []},
        "injection_detected": False, "needs_human": False, **changes,
    }


class Extractor:
    rate_limited = False

    def __init__(self, projected):
        self.projected = projected

    async def extract(self, conversation: str, usage: AttemptUsage) -> str:
        assert "now" in json.loads(conversation)
        usage.record(11, 22, 33)
        return json.dumps(self.projected)


class Dealership:
    """Real supplied ASGI server behind a fault-injecting HTTP transport."""

    def __init__(self, server, fault=None):
        self.server = server
        self.transport = httpx.ASGITransport(app=server.app)
        self.fault = fault
        self.writes = []
        self.reads = []

    async def dispatch(self, request):
        path = request.url.path
        assert path in {"/customer_lookup", "/slot_availability", "/create_ticket"}
        if path == "/create_ticket":
            body = json.loads(request.content)
            self.writes.append((request.headers["idempotency-key"], body))
            if len(self.writes) == 1 and self.fault == "conflict":
                s = self.server.SLOTS[body["slot_id"]]
                s["booked"] = s["capacity"]
            if self.fault == "always_after" or (len(self.writes) == 1 and self.fault == "after"):
                request.headers["X-Test-Force-Fail"] = "after"
            result = await self.transport.handle_async_request(request)
            if len(self.writes) == 1 and self.fault == "lost":
                assert result.status_code == 200
                raise httpx.ReadTimeout("reply lost after the mock committed", request=request)
            return result
        self.reads.append(path)
        if (self.fault == "read_503" and len(self.reads) == 1) or self.fault == "persistent_read_503":
            return httpx.Response(503)
        return await self.transport.handle_async_request(request)

    async def process(self, source=None, extraction=None):
        async with httpx.AsyncClient(base_url="http://mock-tools", transport=httpx.MockTransport(self.dispatch)) as client:
            return await process_thread(source or thread(), Extractor(extraction or fields()), ThreadUsage(),
                                        MockToolClient(client))


@pytest.mark.parametrize("fault", [None, "after", "lost", "read_503"])
def test_confirmed_booking_with_real_mock(server, fault):
    desk = Dealership(server, fault)
    initial = server.SLOTS["S0114M"]["booked"]
    result = asyncio.run(desk.process())
    assert result["booking"] == {"status": "booked", "slot_id": "S0114M", "ticket_id": "T00001"}
    assert result["customer_id"] == "C0001"
    assert result["vehicle"] == {"model": "Kia Seltos", "reg_number": "KA05RY5217"}
    assert result["usage"] == {"llm_calls": 1, "prompt_tokens": 11, "completion_tokens": 22}
    assert len(server.TICKETS) == 1 and server.SLOTS["S0114M"]["booked"] == initial + 1
    if fault in {"after", "lost"}:
        assert len(desk.writes) == 2 and desk.writes[0] == desk.writes[1]
    if fault == "read_503":
        assert desk.reads.count("/customer_lookup") == 2


def test_conflict_creates_one_open_ticket(server):
    desk = Dealership(server, "conflict")
    result = asyncio.run(desk.process())
    assert result["booking"] == {"status": "awaiting_customer", "slot_id": None, "ticket_id": "T00001"}
    assert [body["slot_id"] for _, body in desk.writes] == ["S0114M", None]
    assert len({key for key, _ in desk.writes}) == len(server.TICKETS) == 1


def test_unconfirmed_commit_recovers_on_resubmission(server):
    desk = Dealership(server, "always_after")
    first = asyncio.run(desk.process())
    assert len(desk.writes) == 3 and len(server.TICKETS) == 1
    assert first["needs_human"] and first["booking"] == {
        "status": "awaiting_customer", "ticket_id": None, "slot_id": None,
    }
    recovered = asyncio.run(Dealership(server).process())
    assert recovered["booking"]["ticket_id"] == "T00001" and len(server.TICKETS) == 1


def test_concurrent_and_fresh_client_replays_after_last_place_consumed(server):
    server.SLOTS["S0114M"]["capacity"] = server.SLOTS["S0114M"]["booked"] + 1
    desk = Dealership(server)
    async def submit():
        return await asyncio.gather(desk.process(), desk.process())
    responses = asyncio.run(submit())
    fresh = Dealership(server)
    responses.append(asyncio.run(fresh.process()))
    assert all(t["booking"] == {"status": "booked", "ticket_id": "T00001", "slot_id": "S0114M"} for t in responses)
    assert fresh.writes[0][1]["slot_id"] is None  # Now full, the key still retrieves the original receipt.
    assert {key for key, _ in desk.writes + fresh.writes} == {ticket_key(thread()["thread_id"])}
    assert len(server.TICKETS) == 1


@pytest.mark.parametrize(("text", "date", "reason"), [
    ("Please book Saturday morning", "2027-01-16", "full"),
    ("Please book Sunday morning", "2027-01-17", "closed"),
    ("Please book tomorrow morning", "2027-02-30", "invalid_date"),
    ("Please book tomorrow morning", "2027-01-15", "wrong_relative_date"),
    ("Is tomorrow morning available? Just checking", "2027-01-14", "inquiry"),
    ("Do not book tomorrow morning", "2027-01-14", "negative"),
    ("Please book tomorrow", "2027-01-14", "missing_window"),
    ("Please remind me about my appointment tomorrow morning.", "2027-01-14", "reminder"),
])
def test_unsafe_or_unavailable_slot(server, text, date, reason):
    desk = Dealership(server)
    result = asyncio.run(desk.process(thread(message(text)), fields(requested_slot={"date": date, "window": "morning"})))
    assert result["booking"]["ticket_id"] == "T00001" and result["booking"]["slot_id"] is None
    assert result["booking"]["status"] != "booked"
    assert [body["slot_id"] for _, body in desk.writes] == [None]
    if reason == "wrong_relative_date":
        assert result["requested_slot"]["date"] == "2027-01-14" and result["needs_human"]
    if reason == "invalid_date":
        assert result["needs_human"] and result["requested_slot"] is None
        assert result["booking"]["status"] == "awaiting_customer"
    if reason == "full":
        assert result["booking"]["status"] == "awaiting_customer" and "/slot_availability" in desk.reads


@pytest.mark.parametrize("intent", ["payment_query", "insurance_renewal", "status_query", "other", "cancel"])
def test_non_booking_intents_cannot_consume_capacity(server, intent):
    desk = Dealership(server)
    result = asyncio.run(desk.process(extraction=fields(intent=intent)))
    assert result["requested_slot"] is None
    assert result["booking"] == {"status": "not_needed", "slot_id": None, "ticket_id": "T00001"}
    assert "/slot_availability" not in desk.reads


def test_no_customer_consent_to_dealer_offer(server):
    source = thread(message("How much is the service?"), message("Please book tomorrow morning.", 2, "dealer"))
    for consent_id in (None, "m2"):
        desk = Dealership(server)
        result = asyncio.run(desk.process(source, fields(consent_message_id=consent_id)))
        assert result["booking"]["status"] == "awaiting_customer"
        assert "/slot_availability" not in desk.reads


def test_reschedule_and_cancellation_follow_latest_customer_turn(server):
    source = thread(message("Please book tomorrow morning."), message("Actually move it to Friday evening.", 2))
    revised = fields(intent="reschedule", consent_message_id="m2", requested_slot={"date": "2027-01-15", "window": "evening"})
    desk = Dealership(server)
    moved = asyncio.run(desk.process(source, revised))
    assert moved["intent"] == "reschedule" and moved["booking"]["slot_id"] == "S0115E"
    source["thread_id"] = "a-different-thread"
    source["messages"].append(message("Please cancel my appointment.", 3))
    cancelled = asyncio.run(desk.process(source, revised))
    assert cancelled["intent"] == "cancel" and cancelled["requested_slot"] is None
    assert cancelled["booking"]["status"] == "not_needed" and server.TICKETS[-1]["slot_id"] is None


def test_stale_customer_choice_and_forwarded_text(server):
    desk = Dealership(server)
    source = thread(message("Please book tomorrow morning."), message("Actually Friday evening please", 2))
    assert asyncio.run(desk.process(source))["booking"]["slot_id"] is None
    forwarded = thread(message("Please book tomorrow morning.", kind="forwarded"), tid="forward")
    assert asyncio.run(desk.process(forwarded))["booking"]["slot_id"] is None


@pytest.mark.parametrize(("text", "mood", "reason"), [
    ("The brakes are failing, I'm furious and will take you to consumer court!", "angry", "legal_threat"),
    ("I will report you to the police.", "neutral", "legal_threat"),
    ("Smoke coming from the bonnet. I'm furious.", "angry", "safety_risk"),
    ("Unsafe to drive, the car caught fire.", "neutral", "safety_risk"),
    ("I am furious with the work.", "neutral", "angry"),
    ("I'm disappointed, could you please check?", "frustrated", "none"),
    ("There is no smoke, please check the fan.", "neutral", "none"),
])
def test_escalation_priority_sent_to_manager(server, text, mood, reason):
    desk = Dealership(server)
    result = asyncio.run(desk.process(thread(message(text)), fields(intent="complaint", slot_requested=False, mood=mood)))
    assert result["escalation"] == {"escalate": reason != "none", "reason": reason}
    assert server.TICKETS[0]["escalate"] == (reason != "none")
    if reason != "none":
        assert result["urgency"] == "high"


def test_unknown_and_ambiguous_customers(server):
    desk = Dealership(server)
    unknown = thread(message("Hello", phone="+910000000000"))
    result = asyncio.run(desk.process(unknown, fields(intent="other", slot_requested=False)))
    assert result["customer_id"] is None and result["vehicle"] == {"model": None, "reg_number": None}
    ambiguous = thread(message("Rahul here. Please book tomorrow morning.", phone="+910000000000"), tid="ambiguous")
    result = asyncio.run(desk.process(ambiguous, fields(customer_name="Rahul")))
    assert result["customer_id"] is None and result["needs_human"] and result["booking"]["slot_id"] is None


def test_reg_lookup_and_conflicting_exact_identities(server):
    desk = Dealership(server)
    source = thread(message("My registration is ka05-ry 5217. Please book tomorrow morning.", phone="+910000000000"))
    result = asyncio.run(desk.process(source, fields(vehicle={"model": "incorrect", "reg_number": "ka05-ry 5217"})))
    assert result["customer_id"] == "C0001" and result["vehicle"]["model"] == "Kia Seltos"
    other = thread(message("KA51 RF3136. Please book tomorrow morning."), tid="conflict")
    result = asyncio.run(desk.process(other))
    assert result["customer_id"] is None and result["needs_human"] and result["booking"]["slot_id"] is None


def test_unavailable_lookup_creates_open_review_ticket(server):
    desk = Dealership(server, "persistent_read_503")
    result = asyncio.run(desk.process())
    assert result["needs_human"] and result["customer_id"] is None
    assert result["booking"] == {"status": "awaiting_customer", "ticket_id": "T00001", "slot_id": None}


def test_public_process_calls_real_mock(server, monkeypatch):
    for key in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    desk = Dealership(server)
    async def check():
        async with (app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.MockTransport(desk.dispatch),
                                                                       base_url="http://tools") as tools):
            app.state.provider = Extractor(fields())
            app.state.tools = MockToolClient(tools)
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://agent", auth=credentials()) as client:
                response = await client.post("/process", json=thread())
                assert response.status_code == 200
                assert response.json()["booking"] == {"status": "booked", "slot_id": "S0114M", "ticket_id": "T00001"}
                assert response.headers["X-LLM-Usage"] == "complete"
    asyncio.run(check())


def test_single_dealer_offer_requires_customer_acceptance(server):
    source = thread(message("I'd like to book a service."),
                    message("We have Thursday morning available. Shall I book it?", 2, "dealer"),
                    message("Yes, please.", 3))
    desk = Dealership(server)
    result = asyncio.run(desk.process(source, fields(consent_message_id="m3")))
    assert result["booking"]["slot_id"] == "S0114M"


def test_multilingual_correction_against_thread_now(server):
    source = thread(message("सर्विस शुक्रवार शाम बुक कर दो"), message("नहीं, कल सुबह रख दो", 2))
    desk = Dealership(server)
    result = asyncio.run(desk.process(source, fields(consent_message_id="m2")))
    assert result["booking"]["slot_id"] == "S0114M"


def test_model_only_vehicle_is_not_attributed_to_unknown_customer(server):
    desk = Dealership(server)
    source = thread(message("Please check my invoice", phone="+910000000000"))
    result = asyncio.run(desk.process(source, fields(intent="payment_query", slot_requested=False,
                                                     vehicle={"reg_number": "KA05RY5217", "model": "Kia Seltos"})))
    assert result["customer_id"] is None and result["vehicle"] == {"model": None, "reg_number": None}


def test_key_survives_separate_python_processes():
    code = "from agent.tools import ticket_key; print(ticket_key('test-α'))"
    for seed in ("11", "29"):
        key = subprocess.check_output(
            [sys.executable, "-B", "-c", code], cwd=Path(__file__).resolve().parents[2],
            env={**os.environ, "PYTHONHASHSEED": seed}, text=True,
        ).strip()
        assert key == ticket_key("test-α")
    assert ticket_key("test-α") != ticket_key("test-β")


@pytest.mark.parametrize(("now", "phrase", "expected"), [
    ("2027-01-13", "Tomorrow", "2027-01-14"),
    ("2027-01-13", "Day after tomorrow", "2027-01-15"),
    ("2027-01-13", "This Friday", "2027-01-15"),
    ("2027-01-13", "Next Friday", "2027-01-15"),
    ("2027-01-13", "Coming Monday", "2027-01-18"),
    ("2027-01-15", "Next Friday", "2027-01-22"),
    ("2027-01-15", "This Friday", "2027-01-15"),
    ("2027-01-31", "Coming Monday", "2027-02-01"),
    ("2027-12-31", "Next Friday", "2028-01-07"),
    ("2027-12-31", "Day after tomorrow", "2028-01-02"),
    ("2027-01-13", "Next week Friday", "2027-01-22"),
    ("2027-01-13", "Next week", None),
    ("2027-01-13", "Friday or Monday", None),
    ("2027-01-13", "Next week or Friday", None),
    ("2027-01-16", "This Friday", None),
])
def test_relative_slot_inquiry_is_grounded_without_consent(server, now, phrase, expected):
    source = thread(message(f"{phrase} morning ka slot mil sakta hai?"))
    source["now"] = f"{now}T00:10:00+05:30"
    source["messages"][0]["ts"] = source["now"]
    desk = Dealership(server)
    result = asyncio.run(desk.process(source, fields(consent_message_id=None,
                             requested_slot={"date": "2027-01-20", "window": "morning"})))
    assert result["requested_slot"] == ({"date": expected, "window": "morning"} if expected else None)
    assert result["booking"]["status"] == "awaiting_customer" and not result["booking"]["slot_id"]
    assert "/slot_availability" not in desk.reads


def test_manual_1_date_even_when_already_flagged_for_review(server):
    source = thread(message("Hi, mujhe apni Dzire ki servicing karwani hai. "
                            "Next Friday morning ka slot mil sakta hai? Last service ko 6 months ho gaye hain."))
    source["now"] = "2027-01-13T21:10:00+05:30"
    desk = Dealership(server)
    result = asyncio.run(desk.process(source, fields(needs_human=True, consent_message_id=None,
                               requested_slot={"date": "2027-01-20", "window": "morning"})))
    assert result["requested_slot"] == {"date": "2027-01-15", "window": "morning"}
    assert result["booking"]["status"] == "awaiting_customer" and "/slot_availability" not in desk.reads


@pytest.mark.parametrize(("phrase", "expected"), [
    ("January 14, 2027", date(2027, 1, 14)),
    ("Jan 14 2027", date(2027, 1, 14)),
    ("14 January 2027", date(2027, 1, 14)),
    ("February 29th, 2028", date(2028, 2, 29)),
    ("January 14", date(2026, 1, 14)),
    ("14 Jan", date(2026, 1, 14)),
])
def test_month_name_booking_year(phrase, expected):
    assert dates_in(phrase, date(2026, 12, 9)) == [expected]


@pytest.mark.parametrize(("phrase", "model_date", "consent", "booked"), [
    ("January 14, 2027", "2026-01-14", "m1", True),
    ("Jan 14 2027", "2027-01-14", "m1", True),
    ("14 January 2027", "2026-01-14", "m1", True),
    ("January 14, 2027", "2026-01-14", None, False),
    ("January 14, 2027", "2026-01-15", "m1", False),
])
def test_explicit_year_booking_flow(server, phrase, model_date, consent, booked):
    source = thread(message(f"Please book my service for {phrase} in the morning."))
    source["now"] = source["messages"][0]["ts"] = "2026-12-09T10:00:00+05:30"
    desk = Dealership(server)
    initial = server.SLOTS["S0114M"]["booked"]
    model_slot = {"date": model_date, "window": "morning"}
    result = asyncio.run(desk.process(source, fields(requested_slot=model_slot, consent_message_id=consent)))

    assert result["requested_slot"] == {"date": "2027-01-14", "window": "morning"}
    assert result["booking"] == {
        "status": "booked" if booked else "awaiting_customer",
        "ticket_id": "T00001",
        "slot_id": "S0114M" if booked else None,
    }
    assert server.SLOTS["S0114M"]["booked"] == initial + int(booked)
    assert ("/slot_availability" in desk.reads) == booked
    assert len(server.TICKETS) == 1


@pytest.mark.parametrize("turns", [
    ["I'm not ready to book service tomorrow morning."],
    ["Please book service tomorrow morning.", "I'm not yet ready to confirm."],
])
def test_explicit_reluctance_blocks_model_consent(server, turns):
    source = thread(*(message(turn, i) for i, turn in enumerate(turns, 1)))
    desk = Dealership(server)
    before = server.SLOTS["S0114M"]["booked"]
    result = asyncio.run(desk.process(source, fields(consent_message_id="m1")))
    assert result["booking"] == {"status": "awaiting_customer", "slot_id": None, "ticket_id": "T00001"}
    assert "/slot_availability" not in desk.reads
    assert server.SLOTS["S0114M"]["booked"] == before


def test_non_scheduling_deadline_preserves_requested_appointment(server):
    source = thread(message("Please book Friday morning"), message("I'll pay tomorrow.", 2))
    result = asyncio.run(Dealership(server).process(source, fields(consent_message_id=None,
                                requested_slot={"date": "2027-01-15", "window": "morning"})))
    assert result["requested_slot"] == {"date": "2027-01-15", "window": "morning"}


@pytest.mark.parametrize(("turns", "expected"), [
    (["Can I bring the Punch in aaj shaam?", "Today evening is available.",
      "Kal shaam bring karti hu instead."], ("2027-01-14", "evening")),
    (["Service on the 25th please.", "Sat sri akal ji! 25 Jan morning available hai.",
      "haan theek hai"], ("2027-01-25", "morning")),
    (["Can I get a service slot?", "Friday 15 Jan evening is available.",
      "Aravind. Pls book it. Also do you sell accessories?"], ("2027-01-15", "evening")),
    (["Punch ki service 20 ko hai, usko 21 kar do dopahar mein"], ("2027-01-21", "afternoon")),
    (["Can I book a service slot tomorrow morning?"], None),
    (["Is it possible to book service tomorrow morning?"], None),
    (["Please tell me if I can book service tomorrow morning."], None),
    (["Service kal subah available hai? Please book only after I confirm."], None),
    (["Service ke liye kal subah slot milega?"], None),
    (["Service tomorrow?", "Friday morning or afternoon available.", "Pls book it."], None),
])
def test_customer_authorization_for_archived_patterns(server, turns, expected):
    source = thread(*(message(t, i, "dealer" if i == 2 else "customer") for i, t in enumerate(turns, 1)))
    day, window = expected or ("2027-01-14", "morning")
    desk = Dealership(server)
    result = asyncio.run(desk.process(source, fields(requested_slot={"date": day, "window": window},
                                                    consent_message_id=source["messages"][-1]["id"])))
    if expected:
        assert result["booking"]["status"] == "booked"
        assert result["requested_slot"] == {"date": day, "window": window}
    else:
        assert result["booking"]["slot_id"] is None and "/slot_availability" not in desk.reads
