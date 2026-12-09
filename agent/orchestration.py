import asyncio
import json
import logging
from dataclasses import asdict, dataclass, field
from typing import Any

from .dealership import TicketPlan, issue_ticket, prepare_booking
from .signals import grounded_lead, injection_attempt, reconcile_urgency
from .tools import MockToolClient, ToolError
from .extraction import InvalidExtraction, parse_extraction
from .llm import AttemptUsage, LLMProvider, ProviderError

logger = logging.getLogger("uvicorn.error.trackaroo")


@dataclass
class ThreadUsage:
    attempts: list[AttemptUsage] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return all(a.prompt is not None and a.completion is not None for a in self.attempts)

    def totals(self) -> dict[str, int]:
        return {
            "llm_calls": len(self.attempts),
            "prompt_tokens": sum(a.prompt for a in self.attempts if a.prompt is not None),
            "completion_tokens": sum(a.completion for a in self.attempts if a.completion is not None),
        }


def abstention(thread: dict[str, Any]) -> dict[str, Any]:
    """Schema defaults when extraction is unavailable or unreliable."""
    return {
        "thread_id": thread["thread_id"],
        "customer_id": None,
        "intent": "other",
        "vehicle": {"model": None, "reg_number": None},
        "issue_category": "none",
        "urgency": "low",
        "mood": "neutral",
        "requested_slot": None,
        "booking": {"status": "not_needed", "slot_id": None, "ticket_id": None},
        "escalation": {"escalate": False, "reason": "none"},
        "sales_lead": {"is_lead": False, "interest": "none", "evidence": []},
        "injection_detected": False,
        "needs_human": True,
        "usage": {"llm_calls": 0, "prompt_tokens": 0, "completion_tokens": 0},
    }


async def prepare_thread(
    thread: dict[str, Any], provider: LLMProvider | None, usage: ThreadUsage, tools: MockToolClient | None = None,
) -> TicketPlan:
    ticket = abstention(thread)
    result = None
    outcome = "unconfigured"
    if provider is not None:
        # Include every turn, including Hindi text directly when it can be encoded in UTF-8.
        conversation = json.dumps(thread, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8", "backslashreplace"
        ).decode("utf-8")
        repair_schema = False
        for attempt_index in range(2):
            if provider.rate_limited:
                outcome = "rate_limit_cooldown"
                break
            attempt = AttemptUsage()
            usage.attempts.append(attempt)
            try:
                if repair_schema:
                    raw = await provider.extract(conversation, attempt, repair_schema=True)
                else:
                    raw = await provider.extract(conversation, attempt)
                result = parse_extraction(raw, thread)
            except ProviderError as exc:
                outcome = exc.kind
                if exc.kind == "json_validate_failed" and attempt_index == 0:
                    repair_schema = True
                    continue
                if exc.retryable and attempt_index == 0 and exc.delay <= 2.0:
                    await asyncio.sleep(exc.delay)
                    continue
                break
            except InvalidExtraction:
                outcome = "invalid_extraction"
                break
            ticket.update(result.fields)
            if result.slot_requested:
                ticket["booking"]["status"] = "awaiting_customer"
            outcome = "extracted"
            break

    if result is None:
        ticket["sales_lead"], _ = grounded_lead(thread, ticket["sales_lead"])
    ticket["injection_detected"] |= injection_attempt(thread)
    ticket["usage"] = usage.totals()
    # JSON escaping keeps customer-controlled identifiers on a single log line.
    logger.info("llm_usage %s", json.dumps({
        "thread_id": thread["thread_id"], "outcome": outcome,
        "attempts": [asdict(a) for a in usage.attempts],
        "complete": usage.complete, **ticket["usage"],
    }))
    plan = await prepare_booking(thread, ticket, result, tools) if tools is not None else TicketPlan(ticket)
    reconcile_urgency(thread, ticket)
    return plan


async def process_thread(
    thread: dict[str, Any], provider: LLMProvider | None, usage: ThreadUsage, tools: MockToolClient | None = None,
    identity: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """Standalone workflow. The HTTP entry point checkpoints these phases around ticket creation."""
    plan = await prepare_thread(thread, provider, usage, tools)
    if tools is not None:
        try:
            await issue_ticket(plan, tools)
        except ToolError:
            plan.ticket["needs_human"] = True
    if identity is not None:
        identity["name"] = plan.name
    return plan.ticket
