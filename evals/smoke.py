"""Smoke check.

The tool half always runs. The model half runs after the download.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.agent import DRAFT_PATH, TARGET_PATH
from bot.loop import Glossary, load_tools, new_session, skill_catalog
from bot.mcp_connections.glossary_server import handle


def check(name, ok, detail=""):
    mark = "ok" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    return ok


def main():
    passed = True
    tools = load_tools()
    passed &= check(
        "tools discovered",
        set(tools) == {"map_architecture", "read_seed", "read_image", "speak"},
    )

    ctx = new_session()
    arch = tools["map_architecture"]["run"]({}, ctx)
    paths = [item["path"] for item in arch["files"]]
    passed &= check(
        "map lists the loop",
        "bot/loop.py" in paths,
        f"{len(paths)} files",
    )

    seed = tools["read_seed"]["run"]({}, ctx)
    passed &= check("seed file copied", seed["found"] is True)

    skills = skill_catalog()
    passed &= check(
        "skill description only",
        {item["name"] for item in skills} == {"architecture-tour", "ocr", "speak"},
    )

    listed = handle({"method": "tools/list"})
    defined = handle(
        {"method": "tools/call", "arguments": {"term": "hook"}}
    )
    passed &= check(
        "glossary defines hook",
        listed["tools"][0]["name"] == "define_term" and defined["isError"] is False,
    )

    glossary = Glossary()
    try:
        over_stdio = glossary.request(
            {"method": "tools/call", "arguments": {"term": "skill"}}
        )
    finally:
        glossary.close()
    passed &= check("stdio glossary", over_stdio.get("term") == "skill")

    if not TARGET_PATH.is_file() or not DRAFT_PATH.is_file():
        print("[skip] model turn — download the model first")
        return 0 if passed else 1

    from bot.loop import load_model, run_turn

    print("[..] loading model")
    model = load_model()
    result = run_turn("How are you built?", model)
    used_map = "map_architecture" in result["called"]
    passed &= check(
        "tour calls map_architecture",
        used_map,
        ", ".join(result["called"]) or "no calls",
    )
    log = ROOT / "logs" / f"{result['session_id']}.jsonl"
    types = [json.loads(line)["type"] for line in log.read_text().splitlines()]
    passed &= check(
        "hook recorded the turn",
        "message.received" in types and "turn.completed" in types,
    )
    print("--- reply ---")
    print(result["text"])
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
