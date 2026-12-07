"""Warm local engines. Speech-to-text and OCR stay loaded between requests."""

from __future__ import annotations

import atexit
import base64
import json
import mimetypes
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from bot.agent import (
    OCR_MMPROJ,
    OCR_PATH,
    WHISPER_MODEL,
    llama_server_path,
    whisper_server_path,
)

_OCR = None
_WHISPER = None


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _Process:
    def __init__(self, name, command, log_path):
        self.name = name
        self.command = command
        self.log_path = Path(log_path)
        self.proc = None
        self.base = ""
        self.log_file = None

    def start(self, health_path="/health"):
        if self.proc is not None and self.proc.poll() is None:
            return self
        port = _free_port()
        self.base = f"http://127.0.0.1:{port}"
        command = [part.replace("{port}", str(port)) for part in self.command]
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_file = self.log_path.open("w", encoding="utf-8")
        self.proc = subprocess.Popen(
            command,
            stdout=self.log_file,
            stderr=subprocess.STDOUT,
        )
        atexit.register(self.close)
        deadline = time.time() + 180
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"{self.name} stopped. See {self.log_path}")
            try:
                with urllib.request.urlopen(self.base + health_path, timeout=1) as resp:
                    if resp.status == 200:
                        return self
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                time.sleep(0.3)
        raise RuntimeError(f"{self.name} did not become ready. See {self.log_path}")

    def close(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.log_file is not None and not self.log_file.closed:
            self.log_file.close()


def engine_ready(engine):
    return engine is not None and engine.proc is not None and engine.proc.poll() is None


def status():
    return {
        "speech": engine_ready(_WHISPER),
        "ocr": engine_ready(_OCR),
    }


def ocr_engine():
    global _OCR
    if _OCR is None:
        from bot.agent import ROOT

        _OCR = _Process(
            "ocr",
            [
                str(llama_server_path()),
                "-m",
                str(OCR_PATH),
                "--mmproj",
                str(OCR_MMPROJ),
                "-ngl",
                "0",
                "--no-mmproj-offload",
                "-c",
                "2048",
                "--image-max-tokens",
                "256",
                "-t",
                "6",
                "--jinja",
                "--reasoning",
                "off",
                "--host",
                "127.0.0.1",
                "--port",
                "{port}",
            ],
            ROOT / "logs" / "ocr-server.log",
        ).start()
    return _OCR


def read_image_text(image: Path):
    """Read one image. The OCR model stays in memory after the first call."""
    mime = mimetypes.guess_type(image.name)[0] or "image/png"
    encoded = base64.b64encode(image.read_bytes()).decode("ascii")
    body = json.dumps(
        {
            "temperature": 0,
            "max_tokens": 64,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Extract the text in this image. Reply with the text only.",
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{encoded}"},
                        },
                    ],
                }
            ],
        }
    ).encode()
    engine = ocr_engine()
    request = urllib.request.Request(
        engine.base + "/v1/chat/completions",
        data=body,
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=180) as resp:
        payload = json.load(resp)
    message = payload["choices"][0]["message"]
    return (message.get("content") or "").strip()


def whisper_engine():
    global _WHISPER
    if _WHISPER is None:
        binary = whisper_server_path()
        if binary is None or not WHISPER_MODEL.is_file():
            raise RuntimeError("Whisper is not installed. Build bin/whisper.cpp and download ggml-base.bin.")
        from bot.agent import ROOT

        _WHISPER = _Process(
            "whisper",
            [
                str(binary),
                "-m",
                str(WHISPER_MODEL),
                "-t",
                "6",
                "-l",
                "en",
                "-nt",
                "-mc",
                "0",
                "-sns",
                "-bs",
                "1",
                "-bo",
                "1",
                "--no-gpu",
                "--host",
                "127.0.0.1",
                "--port",
                "{port}",
            ],
            ROOT / "logs" / "whisper-server.log",
        ).start(health_path="/")
    return _WHISPER


def transcribe_wav(wav_path: Path):
    """Turn a 16 kHz wav into text. The Whisper model stays loaded."""
    engine = whisper_engine()
    boundary = "----guideboundary"
    audio = wav_path.read_bytes()
    chunk = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{wav_path.name}"\r\n'
        "Content-Type: audio/wav\r\n\r\n"
    ).encode() + audio + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        engine.base + "/inference",
        data=chunk,
        headers={"content-type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(request, timeout=120) as resp:
        raw = resp.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return raw.decode("utf-8", errors="replace").strip()
    text = payload.get("text") or payload.get("result") or ""
    return str(text).strip()


def write_wav(audio: bytes, suffix=".wav"):
    handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    handle.write(audio)
    handle.close()
    return Path(handle.name)
