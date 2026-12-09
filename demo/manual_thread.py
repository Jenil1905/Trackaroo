"""Make a fresh manual submission from a recorded thread without editing the recording."""

import argparse
import json
import os
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo


def fresh_thread(recording: dict, zone: ZoneInfo) -> dict:
    result = deepcopy(recording)
    messages = result["messages"]
    instants = [datetime.fromisoformat(m["ts"]) for m in messages]
    if not instants or any(t.utcoffset() is None for t in instants):
        raise ValueError("A recording must contain messages with timezone-aware timestamps")
    now = datetime.now(timezone.utc)
    latest = max(instants)
    for message, instant in zip(messages, instants):
        message["ts"] = (now - (latest - instant)).astimezone(zone).isoformat()
    result["now"] = now.astimezone(zone).isoformat()
    result["thread_id"] = "MANUAL-" + uuid4().hex
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--timezone", default=os.getenv("TZ") or "Asia/Kolkata")
    args = parser.parse_args()
    print(json.dumps(fresh_thread(json.loads(args.recording.read_text()), ZoneInfo(args.timezone)), ensure_ascii=False))
