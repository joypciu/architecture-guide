"""Server tool. Runs in this process and returns a fixed map."""

from bot.agent import ROOT


def run(_args, _ctx):
    return {
        "effect": "read",
        "root": str(ROOT),
        "files": [
            {"path": "bot/agent.py", "job": "Model repo and limits."},
            {"path": "bot/instructions.md", "job": "Always-on prompt."},
            {"path": "bot/loop.py", "job": "Turn loop."},
            {"path": "bot/tools/map_architecture.py", "job": "This map."},
            {"path": "bot/tools/read_seed.py", "job": "Reads the session seed file."},
            {"path": "bot/skills/architecture-tour/SKILL.md", "job": "Tour procedure. Loaded on demand."},
            {"path": "bot/mcp_connections/glossary_server.py", "job": "Local stdio glossary."},
            {"path": "bot/subagents/glossary-coach/instructions.md", "job": "Child prompt for definitions."},
            {"path": "bot/hooks/trace.py", "job": "Observe-only log."},
            {"path": "bot/sandbox/workspace/START-HERE.md", "job": "Seed copied into each session."},
            {"path": "bot/skills/ocr/SKILL.md", "job": "When to read an image."},
            {"path": "bot/skills/speak/SKILL.md", "job": "When to turn text into a wav file."},
            {"path": "bot/tools/read_image.py", "job": "Runs MiniCPM-OCR on one image."},
            {"path": "bot/tools/speak.py", "job": "Runs ZONOS3-Mini text-to-speech."},
            {"path": "bot/engines.py", "job": "Keeps OCR and Whisper loaded between requests."},
            {"path": "web/server.py", "job": "The local page and the long chat session."},
            {"path": "web/static/index.html", "job": "Speech, chat, and image tabs."},
            {"path": "models/whisper/ggml-base.bin", "job": "Speech-to-text model."},
            {"path": "evals/smoke.py", "job": "Checks the tour path."},
        ],
    }


TOOL = {
    "name": "map_architecture",
    "description": "Return the file map. Call this before an architecture tour.",
    "effect": "read",
    "run": run,
}
