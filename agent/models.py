"""The starter JSON Schemas are the wire models for both API boundaries."""

import hashlib
import json
from datetime import datetime, timezone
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


def parse_timestamp(value: str) -> datetime:
    # RFC 3339 permits lowercase t/z. Keep the original spelling in storage and in the fingerprint.
    return datetime.fromisoformat(value.upper())


def validate_thread(value: Any) -> dict[str, Any]:
    error = next(THREAD.iter_errors(value), None)
    if error:
        path = ".".join(map(str, error.absolute_path)) or "thread"
        if error.validator == "required":
            missing = next(key for key in error.validator_value if key not in error.instance)
            raise InvalidThread(f"{path}.{missing} is required")
        raise InvalidThread(f"{path} failed {error.validator} validation")
    if not value["thread_id"].strip():
        raise InvalidThread("thread_id must contain a non-whitespace character")
    try:
        json.dumps(value, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise InvalidThread("thread contains invalid Unicode") from exc
    seen = set()
    for index, message in enumerate(value["messages"]):
        if message["id"] in seen:
            raise InvalidThread(f"messages.{index}.id duplicates an earlier message ID")
        seen.add(message["id"])
    timestamps = [("now", value["now"])] + [
        (f"messages.{i}.ts", m["ts"]) for i, m in enumerate(value["messages"])
    ]
    for path, instant in timestamps:
        try:
            parse_timestamp(instant).astimezone(timezone.utc)
        except (ValueError, OverflowError) as exc:
            raise InvalidThread(f"{path} is outside the supported timestamp range") from exc
    return value


def fingerprint(thread: dict) -> str:
    # Arrays retain order; string content (including whitespace and timestamps) is significant.
    canonical = json.dumps(thread, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def validate_ticket(value: Any) -> dict[str, Any]:
    if not TICKET.is_valid(value):
        raise InvalidTicket
    return value
