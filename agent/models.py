"""The starter JSON Schemas are the wire models for both API boundaries."""

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schema"


def load_validator(filename: str) -> Draft202012Validator:
    schema = json.loads((SCHEMA_DIR / filename).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker(formats=["date-time"]))


THREAD = load_validator("thread.schema.json")
TICKET = load_validator("ticket.schema.json")


class InvalidThread(ValueError):
    pass


class InvalidTicket(ValueError):
    pass


def validate_thread(value: Any) -> dict[str, Any]:
    if not THREAD.is_valid(value):
        raise InvalidThread
    return value


def validate_ticket(value: Any) -> dict[str, Any]:
    if not TICKET.is_valid(value):
        raise InvalidTicket
    return value
