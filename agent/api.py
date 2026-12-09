from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, Response

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .access import AdvisorAccess
from .advisor import ASSETS, router as advisor_router
from .advisor_store import AdvisorStore, LegacyTicketUnconfirmed, ThreadConflict
from .config import Settings
from .llm import make_provider
from .models import THREAD, TICKET, InvalidThread, InvalidTicket, validate_thread
from .submissions import SubmissionPending, process_once
from .tools import MockToolClient, ToolError


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings.from_env()
    app.state.settings = settings
    app.state.advisor = AdvisorStore(settings.advisor_db)
    await run_in_threadpool(app.state.advisor.initialize, settings.history_root)
    async with (
        httpx.AsyncClient(base_url=settings.mock_tools_url, timeout=5.0) as client,
        httpx.AsyncClient() as model_client,
    ):
        app.state.provider = make_provider(settings.llm, model_client)
        app.state.tools = MockToolClient(client)
        yield


app = FastAPI(title="Trackaroo Service Desk Agent", lifespan=lifespan)
app.add_middleware(AdvisorAccess)
app.include_router(advisor_router)
app.mount("/app/assets", StaticFiles(directory=ASSETS), name="advisor-assets")


LANDING = Path(__file__).with_name("landing")
app.mount("/product-assets", StaticFiles(directory=LANDING), name="product-assets")


@app.get("/", include_in_schema=False)
def product_page() -> FileResponse:
    return FileResponse(LANDING / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/favicon.ico", include_in_schema=False)
def site_icon() -> FileResponse:
    return FileResponse(LANDING / "mark.svg", media_type="image/svg+xml")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/process",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": THREAD.schema}},
        }
    },
    responses={
        200: {"content": {"application/json": {"schema": TICKET.schema}}},
        409: {"description": "Conflicting thread content or legacy ticket requiring reconciliation"},
        422: {"description": "Invalid thread"},
        503: {"description": "Processing pending; retry the identical payload"},
    },
    response_model=None,
)
async def process(request: Request, response: Response) -> dict[str, Any]:
    media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media_type != "application/json" and not media_type.endswith("+json"):
        raise HTTPException(415, "expected_json")

    try:
        body = await request.json()
    except (ValueError, RecursionError):
        raise HTTPException(400, "malformed_json") from None

    try:
        thread = validate_thread(body)
        result = await process_once(thread, request.app.state.advisor, request.app.state.provider, request.app.state.tools)
        response.headers["X-Idempotent-Replay"] = str(result.replay).lower()
        response.headers["X-LLM-Usage"] = result.usage_status
        return result.ticket
    except InvalidThread as exc:
        raise HTTPException(422, str(exc)) from None
    except ThreadConflict:
        raise HTTPException(409, "Thread ID already exists with different content.") from None
    except LegacyTicketUnconfirmed:
        raise HTTPException(409, detail={
            "code": "legacy_ticket_unconfirmed",
            "message": "The original ticket receipt is missing. Reconcile this request with dealership records before taking further action.",
        }) from None
    except SubmissionPending:
        raise HTTPException(503, "Processing pending. Retry the identical payload with the same thread ID.",
                            headers={"Retry-After": "1"}) from None
    except InvalidTicket:
        raise HTTPException(500, "invalid_ticket") from None
    except ToolError:
        raise HTTPException(502, "tool_error") from None
    except Exception:
        # Upstream exceptions can include headers, message text or entire model responses.
        raise HTTPException(500, "internal_error") from None
