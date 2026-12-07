"""Observe-only hook. Appends one JSON line. It never edits the reply."""

import json
from pathlib import Path


def handle(event, ctx):
    path = Path(ctx["log_path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "type": event["type"],
        "sessionId": ctx["session_id"],
        "data": event.get("data", {}),
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
