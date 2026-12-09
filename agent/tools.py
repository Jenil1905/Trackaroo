import asyncio
import hashlib
from typing import Any

import httpx


class ToolError(Exception):
    """Unconfirmed tool operation or unusable response."""


class ToolStatus(ToolError):
    def __init__(self, status: int):
        self.status = status
        super().__init__(status)


def ticket_key(thread_id: str) -> str:
    digest = hashlib.sha256(thread_id.encode("utf-8", "surrogatepass")).hexdigest()
    return f"trackaroo-ticket-v1-{digest}"


class MockToolClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def _request(self, method: str, path: str, *, attempts: int = 2, **kwargs: Any) -> dict:
        for attempt in range(attempts):
            try:
                async with asyncio.timeout(5):
                    response = await self.client.request(method, path, **kwargs)
                if response.status_code == 503:
                    raise ToolError("unavailable")
                if response.status_code != 200:
                    raise ToolStatus(response.status_code)
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError
                return data
            except ToolStatus:
                raise
            except (ToolError, httpx.RequestError, TimeoutError, ValueError) as exc:
                if attempt + 1 == attempts:
                    raise ToolError("tool response unconfirmed") from exc
                await asyncio.sleep(0.1 * (attempt + 1))
        raise AssertionError("at least one attempt required")

    async def health(self) -> None:
        if await self._request("GET", "/health", attempts=1) != {"status": "ok"}:
            raise ToolError("invalid health response")

    async def customers(self, selector: str, value: str) -> list[dict]:
        try:
            data = await self._request("GET", "/customer_lookup", params={selector: value})
        except ToolStatus as exc:
            if exc.status == 404:
                return []
            raise
        rows = data.get("matches") if selector == "name" else [data]
        if not isinstance(rows, list) or not all(
            isinstance(row, dict) and isinstance(row.get("customer_id"), str) and row["customer_id"]
            and isinstance(row.get("vehicles"), list) and all(
                isinstance(v, dict) and isinstance(v.get("reg_number"), str) and isinstance(v.get("model"), str)
                for v in row["vehicles"]
            ) for row in rows
        ):
            raise ToolError("invalid customer response")
        return rows

    async def slot_view(self, slot: dict[str, str]) -> dict | None:
        try:
            data = await self._request("GET", "/slot_availability", params=slot)
        except ToolStatus as exc:
            if exc.status == 404:
                return None
            raise
        if (data.get("date"), data.get("window")) != (slot["date"], slot["window"]):
            raise ToolError("slot mismatch")
        if type(data.get("available")) is not bool or not isinstance(data.get("slot_id"), str) or not data["slot_id"]:
            raise ToolError("invalid slot response")
        return data

    async def create_ticket(self, body: dict) -> dict:
        headers = {"Idempotency-Key": ticket_key(body["thread_id"])}
        data = await self._request("POST", "/create_ticket", attempts=3, headers=headers, json=body)
        slot = data.get("slot_id")
        if ("slot_id" not in data or not isinstance(data.get("ticket_id"), str) or not data["ticket_id"]
                or (slot is not None and (not isinstance(slot, str) or not slot))
                or data.get("status") != ("booked" if slot else "open")):
            raise ToolError("unconfirmed ticket receipt")
        return data
