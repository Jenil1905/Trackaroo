import asyncio
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from agent import api, submissions
from agent.tests.advisor_auth import authorized_client
from agent.dealership import TicketPlan
from agent.config import Settings
from agent.models import InvalidTicket, validate_ticket
from agent.orchestration import abstention
from agent.tools import MockToolClient, ToolError

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def thread() -> dict[str, Any]:
    return json.loads((ROOT / "dev/labelled/threads/D001.json").read_text(encoding="utf-8"))


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, offline_dealership):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with authorized_client(api.app) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_all_starter_threads_abstain_without_external_calls(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    external_request = Mock(side_effect=AssertionError("unexpected outbound HTTP request"))
    monkeypatch.setattr(httpx.AsyncClient, "send", external_request)
    schema = json.loads((ROOT / "schema/ticket.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    paths = sorted((ROOT / "dev").glob("*/threads/*.json"))
    assert paths
    for path in paths:
        source = json.loads(path.read_text(encoding="utf-8"))
        response = client.post("/process", json=source)
        assert response.status_code == 200, path
        ticket = response.json()
        validator.validate(ticket)
        assert ticket["thread_id"] == source["thread_id"]
        assert ticket["needs_human"] is True
        assert ticket["customer_id"] is None
        assert ticket["vehicle"]["model"] is None
        assert ticket["requested_slot"] is None
        assert ticket["booking"] == {"status": "not_needed", "slot_id": None, "ticket_id": "T-test"}
        assert ticket["usage"] == {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
    external_request.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("thread_id", 123),
        ("messages", []),
        ("extra", True),
        ("now", "2027-01-01"),
        ("now", "2027-02-31T10:00:00+05:30"),
        ("now", "2027-01-01T10:00:00"),
    ],
)
def test_invalid_thread(
    client: TestClient, thread: dict[str, Any], field: str, value: Any
) -> None:
    thread[field] = value
    assert client.post("/process", json=thread).status_code == 422


@pytest.mark.parametrize(
    ("field", "value"),
    [("sender", "manager"), ("channel", "email"), ("phone", None), ("ts", "yesterday"),
     ("type", "audio"), ("extra", "unexpected")],
)
def test_invalid_message(
    client: TestClient, thread: dict[str, Any], field: str, value: Any
) -> None:
    thread["messages"][0][field] = value
    assert client.post("/process", json=thread).status_code == 422


def test_missing_required_input_stops_before_orchestration(
    client: TestClient, thread: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    del thread["messages"][0]["text"]
    process = Mock()
    monkeypatch.setattr(submissions, "prepare_thread", process)
    response = client.post("/process", json=thread)
    assert response.status_code == 422
    assert response.json() == {"detail": "messages.0.text is required"}
    process.assert_not_called()


@pytest.mark.parametrize("content", [b"", b"{", b'{"secret":', b"\xff"])
def test_malformed_requests(client: TestClient, content: bytes) -> None:
    response = client.post("/process", content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert response.json() == {"detail": "malformed_json"}


@pytest.mark.parametrize("content", ["null", "[]", '"string"'])
def test_wrong_json_shape(client: TestClient, content: str) -> None:
    response = client.post("/process", content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 422


def test_wrong_content_type(client: TestClient) -> None:
    response = client.post("/process", content="{}", headers={"Content-Type": "text/plain"})
    assert response.status_code == 415


@pytest.mark.parametrize("field", ["customer_id", "requested_slot", "ticket_id", "model"])
def test_nullable_output_fields_are_required(thread: dict[str, Any], field: str) -> None:
    ticket = abstention(thread)
    assert validate_ticket(ticket) == ticket
    container = {"ticket_id": ticket["booking"], "model": ticket["vehicle"]}.get(field, ticket)
    assert container.pop(field) is None
    with pytest.raises(InvalidTicket):
        validate_ticket(ticket)


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [("booking", "status", "open"), ("usage", "prompt_tokens", -1),
     ("sales_lead", "evidence", "quote"), ("vehicle", "extra", True)],
)
def test_invalid_output_is_rejected_at_route(
    client: TestClient, thread: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
    section: str, field: str, value: Any,
) -> None:
    ticket = abstention(thread)
    ticket[section][field] = value
    monkeypatch.setattr(submissions, "prepare_thread", AsyncMock(return_value=TicketPlan(ticket)))
    response = client.post("/process", json=thread)
    assert response.status_code == 500
    assert response.json() == {"detail": "invalid_ticket"}


@pytest.mark.parametrize(
    ("failure", "status", "detail"),
    [(ToolError("sensitive-value"), 502, "tool_error"),
     (RuntimeError("sensitive-value"), 500, "internal_error")],
)
def test_errors_are_safe_and_distinct(
    client: TestClient, thread: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
    failure: Exception, status: int, detail: str,
) -> None:
    monkeypatch.setattr(submissions, "prepare_thread", AsyncMock(side_effect=failure))
    response = client.post("/process", json=thread)
    assert response.status_code == status
    assert response.json() == {"detail": detail}


def test_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "provider-for-test")
    monkeypatch.setenv("LLM_MODEL", "model-for-test")
    monkeypatch.setenv("LLM_API_KEY", "test-only-value")
    monkeypatch.setenv("MOCK_TOOLS_URL", "http://tools.test")
    settings = Settings.from_env()
    assert settings.mock_tools_url == "http://tools.test"
    assert settings.llm.provider == "provider-for-test"
    assert settings.llm.model == "model-for-test"
    assert settings.llm.api_key == "test-only-value"
    assert "test-only-value" not in repr(settings)


@pytest.mark.parametrize("status", [200, 503])
def test_tool_client(status: int) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/health"
        return httpx.Response(status, json={"status": "ok"})

    async def check() -> None:
        async with httpx.AsyncClient(
            base_url="http://tools.test", transport=httpx.MockTransport(respond)
        ) as client:
            tools = MockToolClient(client)
            if status == 200:
                await tools.health()
            else:
                with pytest.raises(ToolError):
                    await tools.health()

    asyncio.run(check())
