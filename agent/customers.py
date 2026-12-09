import re
from typing import Any

from .tools import MockToolClient


def norm_reg(value: str) -> str:
    return re.sub(r"[\s-]", "", value).upper()


PLATE = re.compile(r"\b[A-Z]{2}[\s-]*\d{1,2}[\s-]*[A-Z]{1,3}[\s-]*\d{4}\b", re.I)


async def resolve_customer(tools: MockToolClient, thread: dict, ticket: dict, name: str | None) -> str | None:
    """Reconcile exact selectors before falling back to a grounded, unique name."""
    messages = [m for m in thread["messages"] if m["sender"] == "customer" and m["type"] != "forwarded"]
    text = "\n".join(m["text"] for m in messages)
    clues = ticket["vehicle"]
    plates = {norm_reg(m.group()) for m in PLATE.finditer(text)}
    reg = norm_reg(clues.get("reg_number") or "")
    if not reg and len(plates) == 1:
        reg = next(iter(plates))
    model = (clues.get("model") or "").strip()
    # An unknown customer can still explicitly supply both vehicle details.
    ticket["vehicle"] = {
        "model": model if model and model.casefold() in text.casefold() else None,
        "reg_number": reg if reg in plates else None,
    }
    exact: dict[str, dict[str, Any]] = {}
    phones = dict.fromkeys(m["phone"] for m in thread["messages"] if m["sender"] == "customer")
    for phone in phones:
        for row in await tools.customers("phone", phone):
            exact[row["customer_id"]] = row
    if reg and reg in plates:
        for row in await tools.customers("reg_number", reg):
            exact[row["customer_id"]] = row
    candidates = list(exact.values())
    if not candidates and name and name.strip() and name.casefold() in text.casefold():
        candidates = await tools.customers("name", name.strip())
    if len(candidates) != 1:
        if candidates:
            ticket["needs_human"] = True
            ticket["vehicle"] = {"model": None, "reg_number": None}
        return
    customer = candidates[0]
    ticket["customer_id"] = customer["customer_id"]
    vehicles = customer["vehicles"]
    if reg:
        vehicles = [v for v in vehicles if norm_reg(v["reg_number"]) == reg]
    elif model:
        vehicles = [v for v in vehicles if model.casefold() in v["model"].casefold()]
    elif len(vehicles) > 1 and ticket["intent"] in {"complaint", "status_query"}:
        vehicles = [v for v in vehicles if v.get("open_job")]
    ticket["vehicle"] = {"model": None, "reg_number": None}
    if len(vehicles) == 1:
        ticket["vehicle"] = {"model": vehicles[0]["model"], "reg_number": norm_reg(vehicles[0]["reg_number"])}
    elif reg or model or ticket["intent"] in {"service_booking", "reschedule", "pickup_drop"}:
        ticket["needs_human"] = True
    name = customer.get("name")
    return name if isinstance(name, str) and name.strip() else None
