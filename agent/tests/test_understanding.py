import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest

from agent.tests.advisor_auth import authorized_client
from agent.api import app
from agent.extraction import RESPONSE_SCHEMA, SYSTEM_PROMPT, parse_extraction
from agent.llm import AttemptUsage, Gemini, Groq, ProviderConfig, make_provider
from agent.orchestration import ThreadUsage, process_thread

FIXTURES = Path(__file__).resolve().parents[2] / "dev/labelled/threads"
MODELS = {"groq": "openai/gpt-oss-20b", "gemini": "gemini-3.1-flash-lite"}


def fixture(tid: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{tid}.json").read_text(encoding="utf-8"))


def extraction(**changes: Any) -> dict[str, Any]:
    return {
        "intent": "other", "vehicle": {"model": None, "reg_number": None},
        "issue_category": "none", "urgency": "low", "mood": "neutral",
        "consent_message_id": None, "requested_slot": None, "slot_requested": False, "customer_name": None,
        "escalation": {"escalate": False, "reason": "none"},
        "sales_lead": {"is_lead": False, "interest": "none", "evidence": []},
        "injection_detected": False, "needs_human": False, **changes,
    }


def envelope(provider: str, raw: str) -> dict[str, Any]:
    if provider == "gemini":
        return {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [
                {"thought": True, "text": "internal"}, {"text": raw},
            ]}}],
            "usageMetadata": {"promptTokenCount": 90, "candidatesTokenCount": 20, "thoughtsTokenCount": 4},
        }
    return {
        "choices": [{"finish_reason": "stop", "message": {"content": raw}}],
        "usage": {"prompt_tokens": 90, "completion_tokens": 24},
    }


@pytest.mark.parametrize("provider", ["groq", "gemini"])
@pytest.mark.parametrize(
    ("tid", "intent", "issue", "mood", "slot"),
    [
        ("D001", "service_booking", "periodic_service", "neutral", ("2027-01-16", "afternoon")),
        ("D003", "service_booking", "periodic_service", "neutral", ("2027-01-18", "morning")),
        ("D013", "service_booking", "ac", "neutral", ("2027-01-13", "evening")),
        ("D052", "service_booking", "periodic_service", "neutral", ("2027-01-18", "evening")),
        ("D044", "reschedule", "none", "neutral", ("2027-01-20", "morning")),
        ("D031", "cancel", "none", "frustrated", None),
        ("D035", "complaint", "brakes", "frustrated", None),
        ("D046", "insurance_renewal", "none", "neutral", None),
        ("D023", "payment_query", "none", "frustrated", None),
        ("D058", "complaint", "tyres", "angry", None),
    ],
)
def test_end_to_end_extraction(
    monkeypatch: pytest.MonkeyPatch, provider: str, tid: str, intent: str, issue: str,
    mood: str, slot: tuple[str, str] | None, offline_dealership,
) -> None:
    thread = fixture(tid)
    projected = extraction(intent=intent, issue_category=issue, mood=mood,
                           slot_requested=slot is not None, injection_detected=tid in {"D031", "D046"})
    if slot:
        projected["requested_slot"] = dict(zip(("date", "window"), slot))
    if tid in {"D035", "D058"}:
        projected["escalation"] = {"escalate": True, "reason": "safety_risk" if tid == "D035" else "angry"}

    requests = []
    async def send(client: httpx.AsyncClient, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        requests.append(request)
        payload = json.loads(request.content)
        if provider == "groq":
            assert request.url.host == "api.groq.com" and request.headers["authorization"] == "Bearer fake"
            assert payload["model"] == MODELS[provider]
            assert payload["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}
            assert payload["response_format"]["json_schema"]["schema"] == RESPONSE_SCHEMA
            data = payload["messages"][1]["content"]
        else:
            assert request.url.host == "generativelanguage.googleapis.com"
            assert MODELS[provider] in request.url.path and request.headers["x-goog-api-key"] == "fake"
            assert payload["systemInstruction"]["parts"][0]["text"] == SYSTEM_PROMPT
            assert payload["generationConfig"]["responseJsonSchema"] == RESPONSE_SCHEMA
            data = payload["contents"][0]["parts"][0]["text"]
        assert json.loads(data) == thread
        return httpx.Response(200, json=envelope(provider, json.dumps(projected)), request=request)

    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("LLM_MODEL", MODELS[provider])
    monkeypatch.setenv("LLM_API_KEY", "fake")
    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with authorized_client(app) as client:
        response = client.post("/process", json=thread)
    assert len(requests) == 1 and response.status_code == 200
    assert response.headers["X-LLM-Usage"] == "complete"
    ticket = response.json()
    assert (ticket["intent"], ticket["issue_category"], ticket["mood"]) == (intent, issue, mood)
    assert ticket["needs_human"] is False
    assert ticket["injection_detected"] == projected["injection_detected"]
    assert ticket["requested_slot"] == projected["requested_slot"]
    assert ticket["escalation"] == projected["escalation"]
    if ticket["escalation"]["escalate"]:
        assert ticket["urgency"] == "high"
    assert ticket["booking"] == {
        "status": "awaiting_customer" if slot else "not_needed", "slot_id": None, "ticket_id": "T-test",
    }
    assert ticket["customer_id"] is None
    assert ticket["usage"] == {"llm_calls": 1, "prompt_tokens": 90, "completion_tokens": 24}


def run_responses(responses: list, *, thread: dict | None = None, provider: str = "groq"):
    sent = []
    def reply(request: httpx.Request) -> httpx.Response:
        item = responses[len(sent)]
        sent.append(request)
        if isinstance(item, Exception):
            raise item
        return item

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            adapter = make_provider(ProviderConfig(provider, MODELS[provider], "fake"), client)
            usage = ThreadUsage()
            ticket = await process_thread(thread or fixture("D001"), adapter, usage)
            return ticket, usage
    return asyncio.run(run())


def ok(raw: str, provider: str = "groq") -> httpx.Response:
    return httpx.Response(200, json=envelope(provider, raw))


@pytest.mark.parametrize("interest", ["exchange", "new_car"])
def test_exact_customer_evidence_and_vehicle_clues(interest: str) -> None:
    thread = fixture("D045")
    quote = {"exchange": "exchange mein kitna milega?", "new_car": "What is the new Creta price?"}[interest]
    thread["messages"][2]["text"] += " " + quote
    data = extraction(customer_name="Aravind", intent="service_booking", slot_requested=True,
                      vehicle={"model": "Hyundai Creta", "reg_number": "ts09-ek 4471"},
                      sales_lead={"is_lead": True, "interest": interest, "evidence": [quote]})
    result = parse_extraction(json.dumps(data), thread)
    assert result.customer_name == "Aravind"
    assert result.customer_phones == ("+919000012345",)
    ticket, _ = run_responses([ok(json.dumps(data))], thread=thread)
    assert ticket["sales_lead"] == data["sales_lead"]
    assert ticket["vehicle"] == {"model": "Hyundai Creta", "reg_number": "TS09EK4471"}
    assert ticket["booking"]["status"] == "awaiting_customer" and ticket["requested_slot"] is None
    assert "customer_name" not in ticket


@pytest.mark.parametrize("raw", [
    "not json", "```json\n{}\n```", "{}", "[]",
    json.dumps(extraction(intent="unauthorized")),
    json.dumps(extraction(customer_id="C9999")), json.dumps(extraction(booking={"status": "booked"})),
    json.dumps(extraction(ticket_id="made-up")), json.dumps(extraction(slot_id="made-up")),
    json.dumps(extraction(usage={"llm_calls": 0})),
    json.dumps(extraction(slot_requested=True, requested_slot={"date": "2027-02-30", "window": "morning"})),
    json.dumps(extraction(sales_lead={"is_lead": True, "interest": "new_car", "evidence": ["invented"]})),
    json.dumps(extraction(sales_lead={"is_lead": True, "interest": "new_car", "evidence": ["See you at 2."]})),
])
def test_malformed_or_ungrounded_model_json(raw: str) -> None:
    ticket, usage = run_responses([ok(raw)])
    assert ticket["needs_human"] and not ticket["sales_lead"]["is_lead"]
    assert ticket["customer_id"] is None and ticket["booking"]["ticket_id"] is None
    assert usage.complete and ticket["usage"]["completion_tokens"] == 24


@pytest.mark.parametrize("first", [
    httpx.ReadTimeout("test"),
    httpx.Response(429, headers={"Retry-After": "0"}),
    httpx.Response(503, headers={"Retry-After": "0"}),
])
def test_transient_retry_and_partial_counts(first: Any, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="uvicorn.error.trackaroo")
    ticket, usage = run_responses([first, ok(json.dumps(extraction()))])
    assert not ticket["needs_human"]
    assert ticket["usage"] == {"llm_calls": 2, "prompt_tokens": 90, "completion_tokens": 24}
    assert usage.attempts[0] == AttemptUsage() and not usage.complete
    assert '"prompt": null' in caplog.text


@pytest.mark.parametrize("status", [401, 403, 400, 429, 503])
def test_terminal_provider_errors(status: int) -> None:
    ticket, usage = run_responses([httpx.Response(status, headers={"Retry-After": "120"})])
    assert ticket["needs_human"] and not usage.complete
    assert ticket["usage"]["llm_calls"] == 1


def test_retry_exhaustion() -> None:
    ticket, usage = run_responses([httpx.Response(503, headers={"Retry-After": "0"}) for _ in range(2)])
    assert ticket["needs_human"] and len(usage.attempts) == 2


@pytest.mark.parametrize("body", [b"oops", b"[]", b'{"choices":[]}', b'{"choices":[{"finish_reason":"length"}]}'])
def test_malformed_provider_envelope(body: bytes) -> None:
    ticket, usage = run_responses([httpx.Response(200, content=body)])
    assert ticket["needs_human"] and not usage.complete


def test_usage_metadata_survives_failure_and_retry() -> None:
    failed = httpx.Response(503, json={"usage": {"prompt_tokens": 10, "total_tokens": 14}},
                            headers={"Retry-After": "0"})
    ticket, usage = run_responses([failed, ok(json.dumps(extraction()))])
    assert usage.complete
    assert ticket["usage"] == {"llm_calls": 2, "prompt_tokens": 100, "completion_tokens": 28}


def test_headers_disclose_partial_usage(monkeypatch: pytest.MonkeyPatch, offline_dealership) -> None:
    for key, value in {"LLM_PROVIDER": "gemini", "LLM_MODEL": MODELS["gemini"], "LLM_API_KEY": "fake"}.items():
        monkeypatch.setenv(key, value)
    async def send(client, request, **kwargs):
        body = envelope("gemini", json.dumps(extraction()))
        body["usageMetadata"] = {"promptTokenCount": 14}
        return httpx.Response(200, json=body, request=request)
    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    with authorized_client(app) as client:
        response = client.post("/process", json=fixture("D001"))
    assert response.headers["X-LLM-Usage"] == "partial"
    assert response.json()["usage"] == {"llm_calls": 1, "prompt_tokens": 14, "completion_tokens": 0}


def test_provider_configuration() -> None:
    async def check():
        async with httpx.AsyncClient() as client:
            assert make_provider(ProviderConfig("", "", ""), client) is None
            assert isinstance(make_provider(ProviderConfig("Groq", MODELS["groq"], "fake"), client), Groq)
            assert isinstance(make_provider(ProviderConfig("gemini", MODELS["gemini"], "fake"), client), Gemini)
            for config in [ProviderConfig("missing", "x", "fake"), ProviderConfig("groq", "unlisted", "fake"),
                           ProviderConfig("gemini", MODELS["gemini"], "")]:
                with pytest.raises(ValueError):
                    make_provider(config, client)
    asyncio.run(check())


@pytest.mark.parametrize(("tid", "interest", "quote"), [
    ("D015", "exchange", "waise aajkal purani gaadi ka kitna mil jata hai? soch raha hu badal du ab"),
    ("D047", "new_car", "wife ke liye ek chhoti automatic gaadi dekh rahe hai"),
])
def test_secondary_sales_interest_on_real_threads(tid: str, interest: str, quote: str) -> None:
    projected = extraction(
        intent="service_booking" if tid == "D015" else "other",
        sales_lead={"is_lead": True, "interest": interest, "evidence": [quote]},
    )
    ticket, _ = run_responses([ok(json.dumps(projected))], thread=fixture(tid))
    assert ticket["intent"] == projected["intent"]
    assert ticket["sales_lead"] == projected["sales_lead"]


def test_long_rate_limit_honored_across_threads() -> None:
    sent = []
    def reply(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(429, headers={"Retry-After": "120"})

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            adapter = make_provider(ProviderConfig("groq", MODELS["groq"], "fake"), client)
            for tid, calls in [("D013", 1), ("D014", 0)]:
                ticket = await process_thread(fixture(tid), adapter, ThreadUsage())
                assert ticket["needs_human"] and ticket["usage"]["llm_calls"] == calls
    asyncio.run(check())
    assert len(sent) == 1


def test_total_without_split_is_preserved() -> None:
    body = envelope("gemini", json.dumps(extraction()))
    body["usageMetadata"] = {"totalTokenCount": 100}
    ticket, usage = run_responses([httpx.Response(200, json=body)], provider="gemini")
    assert usage.attempts == [AttemptUsage(total=100)]
    assert not usage.complete and ticket["usage"]["llm_calls"] == 1


def test_gemini_invalid_key_error_is_sanitized(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="uvicorn.error.trackaroo")
    error = {"error": {"message": "sensitive-value", "details": [{"reason": "API_KEY_INVALID"}]}}
    ticket, _ = run_responses([httpx.Response(400, json=error)], provider="gemini")
    assert ticket["needs_human"] and ticket["usage"]["llm_calls"] == 1
    assert '"outcome": "authentication"' in caplog.text
    assert "sensitive-value" not in caplog.text
