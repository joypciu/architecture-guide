"""Workspace tool. Reads a file that was copied into this session."""

from pathlib import Path


def run(_args, ctx):
    path = Path(ctx["workspace"]) / "START-HERE.md"
    if not path.is_file():
        return {"effect": "read", "found": False, "path": str(path)}
    return {
        "effect": "read",
        "found": True,
        "path": str(path),
        "text": path.read_text(encoding="utf-8"),
    }


TOOL = {
    "name": "read_seed",
    "description": "Read START-HERE.md from the session workspace.",
    "effect": "read",
    "run": run,
}
