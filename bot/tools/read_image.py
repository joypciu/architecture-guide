"""Read text from one image with MiniCPM-OCR.

The first call starts a server and keeps the model loaded. Later calls reuse it.
"""

import subprocess
from pathlib import Path

from bot.agent import OCR_MMPROJ, OCR_PATH, ROOT, mtmd_cli_path


def run(args, ctx):
    raw_path = str((args or {}).get("path", "")).strip()
    if not raw_path:
        return {"ok": False, "text": "Pass path, the image file to read."}
    image = Path(raw_path)
    if not image.is_file():
        image = Path(ctx["workspace"]) / raw_path
    if not image.is_file():
        image = ROOT / raw_path
    if not image.is_file():
        return {"ok": False, "text": f"Image not found: {raw_path}"}
    if not OCR_PATH.is_file() or not OCR_MMPROJ.is_file():
        return {
            "ok": False,
            "text": "MiniCPM-OCR weights are missing. Run scripts/download_model.py.",
        }
    try:
        from bot.engines import read_image_text

        text = read_image_text(image)
        if text:
            return {"ok": True, "path": str(image), "text": text}
    except Exception:
        pass
    cli = mtmd_cli_path()
    if not cli.is_file():
        return {"ok": False, "text": f"llama-mtmd-cli is missing at {cli}"}
    completed = subprocess.run(
        [
            str(cli),
            "-m",
            str(OCR_PATH),
            "--mmproj",
            str(OCR_MMPROJ),
            "--image",
            str(image),
            "-p",
            "Extract the text in this image. Reply with the text only.",
            "-n",
            "256",
            "-ngl",
            "0",
            "--no-mmproj-offload",
        ],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        return {"ok": False, "text": detail[-800:]}
    text = _answer(completed.stdout)
    return {"ok": True, "path": str(image), "text": text}


def _answer(stdout):
    lines = []
    for line in stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(
            ("llama", "ggml", "build", "main:", "load", "encode", "clip", "mtmd")
        ):
            continue
        lines.append(stripped)
    return "\n".join(lines[-12:]).strip()


TOOL = {
    "name": "read_image",
    "description": "Read the text in an image file with MiniCPM-OCR. Pass path.",
    "effect": "read",
    "run": run,
}
