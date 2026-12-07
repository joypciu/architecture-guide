"""End-to-end check. Tools first, then one chat session for each prompt."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.agent import OCR_MMPROJ, OCR_PATH, SPEECH_BACKBONE, SPEECH_DECODER, SPEECH_VOICE
from bot.loop import Glossary, load_model, load_tools, new_session, run_turn, skill_catalog
from bot.mcp_connections.glossary_server import handle


def check(name, ok, detail=""):
    mark = "ok" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))
    return ok


def main():
    passed = True
    tools = load_tools()
    passed &= check(
        "tools",
        set(tools) == {"map_architecture", "read_seed", "read_image", "speak"},
    )
    names = {item["name"] for item in skill_catalog()}
    passed &= check("skills", names == {"architecture-tour", "ocr", "speak"})

    ctx = new_session()
    arch = tools["map_architecture"]["run"]({}, ctx)
    passed &= check("map", any(item["path"] == "bot/loop.py" for item in arch["files"]))
    passed &= check("seed", tools["read_seed"]["run"]({}, ctx)["found"] is True)

    glossary = Glossary()
    try:
        defined = glossary.request({"method": "tools/call", "arguments": {"term": "hook"}})
    finally:
        glossary.close()
    listed = handle({"method": "tools/list"})["tools"]
    passed &= check(
        "glossary",
        defined.get("term") == "hook" and bool(listed),
    )

    weights = OCR_PATH.is_file() and OCR_MMPROJ.is_file()
    passed &= check("ocr weights", weights)
    if weights:
        image = ROOT / "evals" / "fixtures" / "hello.png"
        ocr = tools["read_image"]["run"]({"path": str(image)}, ctx)
        passed &= check("ocr reads HELLO", ocr.get("ok") is True and "HELLO" in ocr.get("text", ""))

    speech_weights = all(path.is_file() for path in (SPEECH_BACKBONE, SPEECH_DECODER, SPEECH_VOICE))
    passed &= check("speech weights", speech_weights)
    if speech_weights:
        spoken = tools["speak"]["run"]({"text": "Hello from the architecture guide."}, ctx)
        wav = Path(spoken.get("path", ""))
        passed &= check(
            "speech writes wav",
            spoken.get("ok") is True and wav.is_file() and wav.stat().st_size > 1000,
            spoken.get("text", "")[:180],
        )

    print("[..] loading chat model")
    model = load_model()
    prompts = [
        ("tour", "How are you built?", "map_architecture"),
        ("workspace", "What is in the session workspace?", "read_seed"),
        ("hook", "Define the word hook.", "define_term"),
        ("ocr", "Read the text in evals/fixtures/hello.png", "read_image"),
        ("speak", "Speak this sentence aloud: Hello from the architecture guide.", "speak"),
    ]
    for name, prompt, tool_name in prompts:
        result = run_turn(prompt, model)
        called = result["called"]
        text = (result["text"] or "").strip()
        ok = tool_name in called and bool(text)
        passed &= check(f"chat {name}", ok, ", ".join(called) or "no calls")
        print(text[:400])
        print("---")

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
