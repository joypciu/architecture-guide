"""One turn of the teaching agent.

Read this file from top to bottom. Each function is one box in the architecture.
"""

from __future__ import annotations

import atexit
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from bot.agent import (
    CONTEXT,
    DRAFT_PATH,
    llama_server_path,
    MAX_NEW_TOKENS,
    MAX_STEPS,
    ROOT,
    TARGET_PATH,
)
from bot.hooks.trace import handle as trace_hook

BOT = ROOT / "bot"
SKILLS = BOT / "skills"
TOOLS_DIR = BOT / "tools"
GLOSSARY = BOT / "mcp_connections" / "glossary_server.py"
COACH = BOT / "subagents" / "glossary-coach" / "instructions.md"


def load_tools():
    tools = {}
    for path in sorted(TOOLS_DIR.glob("*.py")):
        if path.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tool = module.TOOL
        tools[tool["name"]] = tool
    return tools


def skill_catalog():
    """Descriptions only. The body stays on disk until the model loads it."""
    catalog = []
    for path in sorted(SKILLS.glob("*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        meta, body = split_frontmatter(text)
        catalog.append(
            {
                "name": meta.get("name", path.parent.name),
                "description": " ".join(meta.get("description", "").split()),
                "path": path,
                "body": body,
            }
        )
    return catalog


def split_frontmatter(text):
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---\n", 4)
    if end < 0:
        return {}, text
    raw = text[4:end]
    meta = {}
    key = None
    buf = []
    for line in raw.splitlines():
        if line.startswith(" ") and key:
            buf.append(line.strip())
            continue
        if ":" in line:
            if key:
                meta[key] = " ".join(buf).strip()
            key, value = line.split(":", 1)
            buf = [value.strip()]
    if key:
        meta[key] = " ".join(buf).strip()
    return meta, text[end + 5 :].lstrip("\n")


def system_prompt(tools, skills):
    instructions = (BOT / "instructions.md").read_text(encoding="utf-8")
    tool_lines = [f"- {name}: {tool['description']}" for name, tool in tools.items()]
    tool_lines.append("- define_term: Look up one word through the glossary process.")
    skill_lines = [f"- {item['name']}: {item['description']}" for item in skills]
    return "\n".join(
        [
            instructions.strip(),
            "",
            "Tools:",
            *tool_lines,
            "",
            "Skills (description only until you load one):",
            *skill_lines,
            "",
            "Subagent:",
            "- glossary-coach: Explain one architecture word in three sentences.",
        ]
    )


_FUNCTION = re.compile(
    r'<function\s+name="([^"]+)"\s*>(.*?)</function>',
    re.DOTALL,
)


def parse_action(text):
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            action = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            action = None
        if isinstance(action, dict) and "action" in action:
            return action
    match = _FUNCTION.search(text)
    if match is None:
        return None
    name = match.group(1)
    params = {
        key: value.strip()
        for key, value in re.findall(
            r'<param\s+name="([^"]+)">\s*(.*?)\s*</param>',
            match.group(2),
            re.DOTALL,
        )
    }
    if name == "skill":
        return {"action": "skill", "name": params.get("name", "")}
    if name == "delegate":
        return {
            "action": "delegate",
            "name": params.get("name", "glossary-coach"),
            "input": params.get("input", ""),
        }
    return {"action": "tool", "name": name, "input": params}


class Glossary:
    """Starts the stdio glossary and keeps the process open for the turn."""

    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, str(GLOSSARY)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

    def request(self, payload):
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        return json.loads(line)

    def close(self):
        if self.proc.poll() is None:
            self.proc.stdin.close()
            self.proc.terminate()
            self.proc.wait(timeout=5)


def new_session():
    session_id = uuid.uuid4().hex[:8]
    workspace = ROOT / "sessions" / session_id
    shutil.copytree(BOT / "sandbox" / "workspace", workspace)
    return {
        "session_id": session_id,
        "workspace": workspace,
        "log_path": ROOT / "logs" / f"{session_id}.jsonl",
    }


def emit(event, ctx):
    trace_hook(event, ctx)


class LlamaServer:
    """One llama.cpp server for the process. The draft GGUF is -md."""

    def __init__(self):
        self.proc = None
        self.base = ""
        self.log_file = None

    def start(self):
        if self.proc is not None:
            return self
        missing = [
            path
            for path in (TARGET_PATH, DRAFT_PATH, llama_server_path())
            if not path.is_file()
        ]
        if missing:
            lines = "\n".join(f"  {path}" for path in missing)
            raise SystemExit(
                "Model files are missing. Run:\n"
                "  .venv/bin/python scripts/download_model.py\n"
                f"{lines}"
            )
        port = _free_port()
        self.base = f"http://127.0.0.1:{port}"
        log_path = ROOT / "logs" / "llama-server.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_file = log_path.open("w", encoding="utf-8")
        self.proc = subprocess.Popen(
            [
                str(llama_server_path()),
                "-m",
                str(TARGET_PATH),
                "-md",
                str(DRAFT_PATH),
                "--spec-type",
                "draft-dspark",
                "--spec-draft-n-max",
                "7",
                "-ngl",
                "0",
                "-ngld",
                "0",
                "-c",
                str(CONTEXT),
                "-t",
                "6",
                "--jinja",
                "--reasoning",
                "off",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            stdout=self.log_file,
            stderr=subprocess.STDOUT,
        )
        atexit.register(self.close)
        self._wait_ready()
        return self

    def _wait_ready(self):
        deadline = time.time() + 180
        while time.time() < deadline:
            if self.proc.poll() is not None:
                self.log_file.flush()
                raise SystemExit(
                    "llama-server stopped. See logs/llama-server.log"
                )
            try:
                with urllib.request.urlopen(self.base + "/health", timeout=1) as resp:
                    if resp.status == 200:
                        return
            except (urllib.error.URLError, TimeoutError):
                time.sleep(0.4)
        raise SystemExit("llama-server did not become ready. See logs/llama-server.log")

    def chat(self, messages, max_tokens=None):
        body = json.dumps(
            {
                "messages": messages,
                "temperature": 0,
                "max_tokens": max_tokens or MAX_NEW_TOKENS,
            }
        ).encode()
        request = urllib.request.Request(
            self.base + "/v1/chat/completions",
            data=body,
            headers={"content-type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=300) as resp:
            payload = json.load(resp)
        message = payload["choices"][0]["message"]
        text = message.get("content") or message.get("reasoning_content") or ""
        return text.strip()

    def close(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.log_file is not None:
            self.log_file.close()
            self.log_file = None


_SERVER = None


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def load_model():
    global _SERVER
    if _SERVER is None:
        _SERVER = LlamaServer().start()
    return _SERVER


def complete(model, messages, max_tokens=None):
    return model.chat(messages, max_tokens or 120)


_NO_TOOLS = re.compile(
    r"\b(do not|don't|do not|without|no)\b.{0,24}\btools?\b",
    re.IGNORECASE,
)
_MEMORY = re.compile(
    r"\b(last answer|you just|you said|already told|what did the image|"
    r"the image say|from earlier|first thing i asked|earlier answer)\b",
    re.IGNORECASE,
)
_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
_STATUS = {
    "map_architecture": "Reading the file map",
    "read_seed": "Reading the session file",
    "read_image": "Reading the image",
    "define_term": "Looking up the word",
    "speak": "Making speech",
}


def pack_history(history):
    """Keep a long chat inside the context window.

    The newest turns stay whole. Older turns become a short recap.
    """
    items = [
        {"role": item["role"], "content": str(item["content"])}
        for item in history
        if item.get("role") in ("user", "assistant") and item.get("content")
    ]
    if len(items) <= 16:
        return items
    older = items[:-16]
    recent = items[-16:]
    lines = []
    for item in older[-40:]:
        text = " ".join(item["content"].split())[:180]
        who = "User" if item["role"] == "user" else "Guide"
        lines.append(f"{who}: {text}")
    return [
        {
            "role": "user",
            "content": "Earlier in this conversation:\n" + "\n".join(lines),
        },
        {
            "role": "assistant",
            "content": "I will use that earlier conversation when you ask about it.",
        },
        *recent,
    ]


def wants_plain_answer(user_text):
    return bool(_NO_TOOLS.search(user_text) or _MEMORY.search(user_text))


def image_from_user(user_text, raw_path, ctx):
    path_text = str(raw_path or "").strip()
    if not path_text or path_text not in user_text:
        return None
    if not path_text.lower().endswith(_IMAGE_SUFFIXES):
        return None
    candidates = [
        Path(path_text),
        Path(ctx["workspace"]) / path_text,
        ROOT / path_text,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def plain_answer(model, messages):
    """One more call after a repeated tool. Strip a leftover function tag."""
    text = complete(
        model,
        messages
        + [
            {
                "role": "user",
                "content": (
                    "Do not call a function. Answer in plain sentences "
                    "from the tool results above."
                ),
            }
        ],
    )
    cleaned = _FUNCTION.sub("", text).strip()
    return cleaned or text.strip()


def _image_in_message(user_text):
    match = re.search(
        r"([\w./-]+\.(?:png|jpg|jpeg|webp|gif|bmp))",
        user_text,
        re.IGNORECASE,
    )
    return match.group(1) if match else ""


def fast_answer(user_text, tools, ctx, glossary, called, status):
    """Answer the common jobs from the tool result, with no extra model pass."""
    image_path = _image_in_message(user_text)
    if image_path and image_from_user(user_text, image_path, ctx) is not None:
        status("Reading the image")
        result = tools["read_image"]["run"]({"path": image_path}, ctx)
        called.append("read_image")
        text = str(result.get("text") or "").strip()
        if result.get("ok"):
            return f"The image says:\n{text}"
        return text or "The image could not be read."

    lowered = user_text.lower()
    if re.search(r"how are you built|architecture tour|name the real files|file map", lowered):
        status("Reading the file map")
        result = tools["map_architecture"]["run"]({}, ctx)
        called.append("map_architecture")
        lines = [f"- `{item['path']}` — {item['job']}" for item in result["files"]]
        return "These are the real files:\n\n" + "\n".join(lines)

    if re.search(r"workspace|what file is copied|session seed", lowered):
        status("Reading the session file")
        result = tools["read_seed"]["run"]({}, ctx)
        called.append("read_seed")
        if result.get("found"):
            return (
                "A new session gets a copy of "
                f"`bot/sandbox/workspace/START-HERE.md`.\n\n{result.get('text', '').strip()}"
            )
        return "The session seed file was not found."

    word = re.search(
        r"\b(?:define(?: the word)?|what is|what does)\s+(?:a |the )?(skill|tool|hook|subagent|sandbox|instruction)s?\b",
        lowered,
    )
    if word and "bot/" not in lowered:
        term = word.group(1)
        status("Looking up the word")
        result = glossary.request(
            {"method": "tools/call", "arguments": {"term": term}}
        )
        called.append("define_term")
        return str(result.get("text") or "").strip()

    spoken = re.search(
        r"(?:speak|read)(?: this sentence)? aloud:\s*(.+)",
        user_text,
        re.IGNORECASE | re.DOTALL,
    )
    if spoken:
        sentence = spoken.group(1).strip().strip('"')
        status("Making speech")
        result = tools["speak"]["run"]({"text": sentence}, ctx)
        called.append("speak")
        if result.get("ok"):
            return f"Spoken. The wav is at {result.get('path')}."
        return str(result.get("text") or "Speech failed.")
    return ""


def run_turn(user_text, model=None, on_status=None, history=None):
    def status(text):
        if on_status is not None:
            on_status(text)

    tools = load_tools()
    skills = skill_catalog()
    skill_by_name = {item["name"]: item for item in skills}
    ctx = new_session()
    glossary = Glossary()
    called = []
    seen_calls = set()
    delegated = False
    last_child = ""
    remembered = [dict(item) for item in (history or [])]

    emit({"type": "message.received", "data": {"text": user_text}}, ctx)

    messages = [
        {"role": "system", "content": system_prompt(tools, skills)},
        *pack_history(remembered),
        {"role": "user", "content": user_text},
    ]
    final = ""

    try:
        final = fast_answer(user_text, tools, ctx, glossary, called, status)
        if not final and wants_plain_answer(user_text):
            status("Answering from this conversation")
            if model is None:
                model = load_model()
            final = plain_answer(model, messages)
        elif not final:
            status("Thinking")
            if model is None:
                model = load_model()
        if not final:
            for _ in range(MAX_STEPS):
                raw = complete(model, messages)
                action = parse_action(raw)
                emit(
                    {
                        "type": "model.output",
                        "data": {"raw": raw, "parsed": action is not None},
                    },
                    ctx,
                )
                if action is None:
                    final = raw
                    break

                kind = action.get("action")
                # A 0.5B model often writes {"action":"read_seed"} and skips "tool".
                if kind in tools or kind == "define_term":
                    action = {
                        "action": "tool",
                        "name": kind,
                        "input": action.get("input") or {},
                    }
                    kind = "tool"
                if kind == "final":
                    final = str(action.get("text", "")).strip()
                    break

                if kind == "tool":
                    name = action.get("name")
                    tool_input = action.get("input") or {}
                    if name == "read_image" and image_from_user(
                        user_text, tool_input.get("path"), ctx
                    ) is None:
                        result = {
                            "isError": True,
                            "text": "No image path in the latest message. Answer from the conversation.",
                        }
                        messages.append({"role": "assistant", "content": raw})
                        messages.append(
                            {
                                "role": "user",
                                "content": "Tool result:\n" + json.dumps(result),
                            }
                        )
                        continue
                    if name == "read_seed" and not re.search(
                        r"\b(workspace|session|seed|copied)\b",
                        user_text,
                        re.IGNORECASE,
                    ):
                        result = {
                            "isError": True,
                            "text": "The user did not ask about the session workspace. Answer from the file map.",
                        }
                        messages.append({"role": "assistant", "content": raw})
                        messages.append(
                            {
                                "role": "user",
                                "content": "Tool result:\n" + json.dumps(result),
                            }
                        )
                        continue
                    if name == "speak" and not re.search(
                            r"\b(speak|aloud|say this|read this aloud)\b",
                            user_text,
                            re.IGNORECASE,
                        ):
                            result = {
                                "isError": True,
                                "text": "The user did not ask you to speak. Answer in text.",
                            }
                            messages.append({"role": "assistant", "content": raw})
                            messages.append(
                                {
                                    "role": "user",
                                    "content": "Tool result:\n" + json.dumps(result),
                                }
                            )
                            continue
                    key = (name, json.dumps(tool_input, sort_keys=True))
                    if key in seen_calls:
                        status("Writing the answer")
                        final = plain_answer(model, messages)
                        break
                    seen_calls.add(key)
                    status(_STATUS.get(name, f"Using {name}"))
                    if name == "define_term":
                        result = glossary.request(
                            {
                                "method": "tools/call",
                                "name": "define_term",
                                "arguments": action.get("input") or {},
                            }
                        )
                    elif name in tools:
                        result = tools[name]["run"](tool_input, ctx)
                    else:
                        result = {"isError": True, "text": f"Unknown tool: {name}"}
                    called.append(name)
                    emit(
                        {
                            "type": "action.result",
                            "data": {"toolName": name, "output": result},
                        },
                        ctx,
                    )
                    messages.append({"role": "assistant", "content": raw})
                    messages.append(
                        {
                            "role": "user",
                            "content": "Tool result:\n" + json.dumps(result),
                        }
                    )
                    continue

                if kind == "skill":
                    status("Loading a procedure")
                    item = skill_by_name.get(action.get("name"))
                    if item is None:
                        result = f"Unknown skill: {action.get('name')}"
                    else:
                        reference = item["path"].parent / "reference.md"
                        extra = ""
                        if reference.is_file():
                            extra = "\n\n" + reference.read_text(encoding="utf-8")
                        result = item["body"] + extra
                    called.append(f"skill:{action.get('name')}")
                    emit(
                        {
                            "type": "skill.loaded",
                            "data": {"name": action.get("name")},
                        },
                        ctx,
                    )
                    messages.append({"role": "assistant", "content": raw})
                    messages.append(
                        {"role": "user", "content": "Skill body:\n" + result}
                    )
                    continue

                if kind == "delegate":
                    if delegated:
                        final = last_child
                        break
                    delegated = True
                    status("Asking the glossary coach")
                    question = str(action.get("input", ""))
                    words = (
                        "skill",
                        "tool",
                        "hook",
                        "subagent",
                        "sandbox",
                        "instruction",
                    )
                    term = next((word for word in words if word in question.lower()), "")
                    evidence = ""
                    if term:
                        looked = glossary.request(
                            {"method": "tools/call", "arguments": {"term": term}}
                        )
                        evidence = str(looked.get("text", ""))
                    child_messages = [
                        {
                            "role": "system",
                            "content": COACH.read_text(encoding="utf-8"),
                        },
                        {
                            "role": "user",
                            "content": (
                                f"Word: {term or question}\n"
                                f"Definition: {evidence}\n"
                                "Explain that definition in three sentences."
                            ),
                        },
                    ]
                    child = complete(model, child_messages)
                    last_child = child
                    called.append(f"delegate:{action.get('name')}")
                    emit(
                        {
                            "type": "subagent.completed",
                            "data": {"name": action.get("name"), "text": child},
                        },
                        ctx,
                    )
                    messages.append({"role": "assistant", "content": raw})
                    messages.append(
                        {"role": "user", "content": "Subagent answer:\n" + child}
                    )
                    continue

                final = raw
                break
    finally:
        glossary.close()

    if not final:
        final = last_child
    final = _FUNCTION.sub("", final).strip()
    remembered.append({"role": "user", "content": user_text})
    remembered.append({"role": "assistant", "content": final})
    emit({"type": "turn.completed", "data": {"text": final, "called": called}}, ctx)
    return {
        "text": final,
        "called": called,
        "session_id": ctx["session_id"],
        "history": remembered,
    }


def main():
    if len(sys.argv) < 2:
        raise SystemExit('Usage: python -m bot.loop "How are you built?"')
    result = run_turn(" ".join(sys.argv[1:]))
    print(result["text"])
    print(f"\n[called] {', '.join(result['called']) or 'nothing'}")
    print(f"[session] {result['session_id']}")
    print(f"[log] logs/{result['session_id']}.jsonl")


if __name__ == "__main__":
    main()
