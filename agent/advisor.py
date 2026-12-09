from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from .advisor_workspace import QueueView, summary

router = APIRouter()
ASSETS = Path(__file__).with_name("cockpit")


class Update(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["new", "in_progress", "follow_up", "resolved", "review_booking"]
    version: Annotated[int, Field(strict=True, ge=1)]


@router.get("/app", include_in_schema=False)
def cockpit() -> FileResponse:
    return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-cache"})


def queue_view(
    workspace: bool = False, view: Literal["queue", "attention", "sales"] = "queue", bucket: str | None = None,
    q: str = "", selected_id: int | None = None,
) -> QueueView | None:
    if not workspace:
        return None
    if bucket is None:
        bucket = "active" if view == "queue" else "all"
    allowed = {
        "queue": {"active", "all", "new", "in_progress", "follow_up", "awaiting", "attention", "resolved"},
        "attention": {"all", "new", "in_progress", "follow_up"},
        "sales": {"all", "new_car", "exchange", "accessories", "extended_warranty"},
    }
    if bucket not in allowed[view]:
        raise HTTPException(422, "Invalid queue filter")
    return QueueView(view, bucket, q, selected_id)


View = Annotated[QueueView | None, Depends(queue_view)]


@router.get("/api/advisor/summary")
def dashboard_summary(request: Request, view: View) -> dict:
    store = request.app.state.advisor
    return store.workspace(view) if view else summary(store.rows())


@router.get("/api/advisor/requests")
def queue(request: Request) -> list[dict]:
    return request.app.state.advisor.rows()


@router.get("/api/advisor/requests/{request_id}")
def detail(request_id: int, request: Request) -> dict:
    row = request.app.state.advisor.detail(request_id)
    if row is None:
        raise HTTPException(404, "Request not found")
    return row


@router.patch("/api/advisor/requests/{request_id}")
def update(request_id: int, change: Update, request: Request, view: View) -> dict:
    status = None if change.action == "review_booking" else change.action
    result = request.app.state.advisor.update(request_id, change.version, status, view)
    if result == "conflict":
        raise HTTPException(409, "This request changed. Refresh before saving.")
    if result == "missing":
        raise HTTPException(404, "Request not found")
    return result
