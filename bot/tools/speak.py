"""Turn text into a wav file with ZONOS3-Mini.

ZONOS3-Mini is text-to-speech. It does not transcribe audio.
"""

import subprocess
from pathlib import Path

from bot.agent import SPEECH_BACKBONE, SPEECH_DECODER, SPEECH_VOICE, zonos_cli_path


def run(args, ctx):
    text = str((args or {}).get("text", "")).strip()
    if not text:
        return {"ok": False, "kind": "text-to-speech", "text": "Pass text to speak."}
    missing = [
        str(path)
        for path in (SPEECH_BACKBONE, SPEECH_DECODER, SPEECH_VOICE)
        if not path.is_file()
    ]
    if missing:
        return {
            "ok": False,
            "kind": "text-to-speech",
            "text": "ZONOS3-Mini weights are missing. Run scripts/download_model.py.",
            "missing": missing,
        }
    cli = zonos_cli_path()
    if cli is None:
        return {
            "ok": False,
            "kind": "text-to-speech",
            "model": "Zyphra/ZONOS3-Mini",
            "weightsReady": True,
            "text": (
                "ZONOS3-Mini turns text into speech. It does not transcribe a recording. "
                "The weights are on disk. This Mac has no zonos3-cli yet. "
                "The ggml build needs Rust, then: cmake -B build && cmake --build build "
                "inside servers/ggml of https://github.com/Zyphra/ZONOS3"
            ),
        }
    out = Path(ctx["workspace"]) / "speech.wav"
    completed = subprocess.run(
        [
            str(cli),
            str(SPEECH_BACKBONE),
            "--zac",
            str(SPEECH_DECODER),
            "--tts",
            text,
            str(out),
            "--speaker-embedding",
            str(SPEECH_VOICE),
            "--cpu",
            "--greedy",
            "--silence-prefill",
            "0",
            "--max",
            "120",
            "--seed",
            "1",
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if completed.returncode != 0 or not out.is_file():
        detail = (completed.stderr or completed.stdout or "no wav written").strip()
        return {"ok": False, "kind": "text-to-speech", "text": detail[-800:]}
    return {
        "ok": True,
        "kind": "text-to-speech",
        "path": str(out),
        "voice": "Wyatt",
        "text": text,
    }


TOOL = {
    "name": "speak",
    "description": "Turn text into speech.wav with ZONOS3-Mini. Pass text. This does not transcribe audio.",
    "effect": "write",
    "run": run,
}
