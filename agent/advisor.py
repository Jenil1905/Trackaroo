from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter()
ASSETS = Path(__file__).with_name("cockpit")


class Update(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["new", "in_progress", "follow_up", "resolved", "review_booking"]
    version: Annotated[int, Field(strict=True, ge=1)]


@router.get("/app", include_in_schema=False)
def cockpit() -> FileResponse:
    return FileResponse(ASSETS / "index.html", headers={"Cache-Control": "no-cache"})


@router.get("/api/advisor/summary")
def summary(request: Request) -> dict:
    rows = request.app.state.advisor.rows()
    return {
        "total": len(rows), "new": sum(r["status"] == "new" for r in rows),
        "awaiting": sum(r["booking"]["status"] == "awaiting_customer" and r["status"] != "resolved" for r in rows),
        "attention": sum(r["attention"] for r in rows), "completed": sum(r["status"] == "resolved" for r in rows),
        "opportunities": sum(r["opportunity"] != "none" for r in rows),
        "dealerships": sorted({r["dealership"] for r in rows if r["dealership"]}),
    }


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
def update(request_id: int, change: Update, request: Request) -> dict:
    status = None if change.action == "review_booking" else change.action
    result = request.app.state.advisor.update(request_id, change.version, status)
    if result == "conflict":
        raise HTTPException(409, "This request changed. Refresh before saving.")
    if result == "missing":
        raise HTTPException(404, "Request not found")
    return detail(request_id, request)
