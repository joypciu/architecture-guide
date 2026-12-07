"""Warm local engines. Speech-to-text and OCR stay loaded between requests."""

from __future__ import annotations

import atexit
import array
import base64
import json
import mimetypes
import re
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import wave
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
            "max_tokens": 96,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Read every word in order. Keep line breaks. Reply with the text only.",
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
                "auto",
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


def trim_wav(wav_path: Path):
    """Drop leading and trailing silence so Whisper does not invent words."""
    try:
        with wave.open(str(wav_path), "rb") as src:
            channels = src.getnchannels()
            width = src.getsampwidth()
            rate = src.getframerate()
            frames = src.readframes(src.getnframes())
    except (wave.Error, EOFError):
        return wav_path
    if width != 2 or rate <= 0:
        return wav_path
    samples = array.array("h")
    samples.frombytes(frames)
    if channels > 1:
        mixed = array.array("h")
        for index in range(0, len(samples), channels):
            mixed.append(sum(samples[index : index + channels]) // channels)
        samples = mixed
    start = 0
    end = len(samples)
    for index, sample in enumerate(samples):
        if abs(sample) > 400:
            start = index
            break
    for index in range(len(samples) - 1, -1, -1):
        if abs(samples[index]) > 400:
            end = index + 1
            break
    pad = int(rate * 0.08)
    start = max(0, start - pad)
    end = min(len(samples), end + pad)
    if end - start < rate // 5:
        return wav_path
    trimmed = samples[start:end]
    out = wav_path.with_name(wav_path.stem + "-trim.wav")
    with wave.open(str(out), "wb") as dst:
        dst.setnchannels(1)
        dst.setsampwidth(2)
        dst.setframerate(rate)
        dst.writeframes(trimmed.tobytes())
    return out


def clean_transcript(text):
    text = " ".join(str(text).split())
    parts = [part.strip(" ,") for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
    if len(parts) >= 2 and len({part.lower() for part in parts}) == 1:
        return parts[0]
    return text


def _form_field(boundary, name, value):
    return (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
        f"{value}\r\n"
    ).encode()


def transcribe_wav(wav_path: Path, language="bn"):
    """Turn a wav into text. Silence is trimmed first. The model stays loaded.

    language is a Whisper code: bn for Bangla, en for English, or auto.
    """
    if language not in ("bn", "en", "auto"):
        language = "bn"
    engine = whisper_engine()
    trimmed = trim_wav(wav_path)
    try:
        audio = trimmed.read_bytes()
        boundary = "----guideboundary"
        fields = _form_field(boundary, "temperature", "0") + _form_field(
            boundary, "language", language
        )
        if language == "bn":
            fields += _form_field(
                boundary,
                "prompt",
                "নিচের কথা বাংলা হরফে লেখা। আমি বাংলায় কথা বলছি।",
            )
            fields += _form_field(boundary, "carry_initial_prompt", "true")
        chunk = (
            fields
            + (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{trimmed.name}"\r\n'
                "Content-Type: audio/wav\r\n\r\n"
            ).encode()
            + audio
            + f"\r\n--{boundary}--\r\n".encode()
        )
        request = urllib.request.Request(
            engine.base + "/inference",
            data=chunk,
            headers={"content-type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(request, timeout=120) as resp:
            raw = resp.read()
    finally:
        if trimmed != wav_path:
            trimmed.unlink(missing_ok=True)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return clean_transcript(raw.decode("utf-8", errors="replace"))
    text = payload.get("text") or payload.get("result") or ""
    text = clean_transcript(text)
    if language == "bn":
        from bot.bangla import to_bangla

        text = to_bangla(text)
    return text


def write_wav(audio: bytes, suffix=".wav"):
    handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    handle.write(audio)
    handle.close()
    return Path(handle.name)
