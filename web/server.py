"""Local page for speech-to-text, chat, and image reading.

Bind is loopback only. Start it with:

    .venv/bin/python web/server.py
"""

from __future__ import annotations

import base64
import json
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.engines import ocr_engine, status, transcribe_wav, whisper_engine, write_wav
from bot.loop import load_model, run_turn
from bot.tools.read_image import run as read_image
from bot.tools.speak import run as speak

STATIC = Path(__file__).resolve().parent / "static"
HOST = "127.0.0.1"
PORT = 8787
CONVERSATIONS = {}
CONVERSATION_LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print(f"[web] {self.address_string()} {fmt % args}")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/history":
            from urllib.parse import parse_qs

            query = parse_qs(urlparse(self.path).query)
            conversation_id = (query.get("id") or [""])[0]
            with CONVERSATION_LOCK:
                history = list(CONVERSATIONS.get(conversation_id, []))
            self._json(200, {"ok": True, "conversationId": conversation_id, "messages": history})
            return
        if path == "/api/health":
            from bot.loop import _SERVER

            chat = _SERVER is not None and _SERVER.proc is not None and _SERVER.proc.poll() is None
            body = status()
            body["chat"] = chat
            body["ok"] = True
            self._json(200, body)
            return
        if path == "/":
            path = "/index.html"
        file_path = (STATIC / path.lstrip("/")).resolve()
        if not str(file_path).startswith(str(STATIC.resolve())) or not file_path.is_file():
            self._json(404, {"ok": False, "text": "Not found"})
            return
        kind = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
        }.get(file_path.suffix, "application/octet-stream")
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("content-length", "0"))
        raw = self.rfile.read(length) if length else b""
        if path == "/api/transcribe":
            kind = self.headers.get("content-type", "")
            language = self.headers.get("x-language", "bn")
            if kind.startswith("audio/"):
                self._finish_transcribe(raw, language)
            else:
                self._transcribe(raw, language)
            return
        if path == "/api/ocr":
            kind = self.headers.get("content-type", "")
            if kind.startswith("image/"):
                self._finish_ocr(raw, kind.split(";")[0])
            else:
                self._ocr(raw)
            return
        if path == "/api/speak":
            self._speak(raw)
            return
        if path == "/api/chat":
            self._chat(raw)
            return
        self._json(404, {"ok": False, "text": "Not found"})

    def _body(self, raw):
        if not raw:
            return {}
        return json.loads(raw)

    def _finish_transcribe(self, audio, language="bn"):
        try:
            if not audio:
                self._json(400, {"ok": False, "text": "No audio."})
                return
            if language not in ("bn", "en", "auto"):
                language = "bn"
            wav = write_wav(audio)
            try:
                text = transcribe_wav(wav, language=language)
            finally:
                wav.unlink(missing_ok=True)
            self._json(200, {"ok": True, "text": text, "language": language})
        except Exception as exc:
            self._json(500, {"ok": False, "text": str(exc)})

    def _transcribe(self, raw, language="bn"):
        try:
            payload = self._body(raw)
            audio = base64.b64decode(payload.get("wav_base64", ""))
            language = payload.get("language") or language
        except Exception as exc:
            self._json(400, {"ok": False, "text": str(exc)})
            return
        self._finish_transcribe(audio, language)

    def _finish_ocr(self, image, mime):
        try:
            if not image:
                self._json(400, {"ok": False, "text": "No image."})
                return
            suffix = ".png" if "png" in mime else ".jpg" if "jpeg" in mime else ".webp"
            path = write_wav(image, suffix=suffix)
            try:
                result = read_image({"path": str(path)}, {"workspace": path.parent})
            finally:
                path.unlink(missing_ok=True)
            self._json(200 if result.get("ok") else 500, result)
        except Exception as exc:
            self._json(500, {"ok": False, "text": str(exc)})

    def _ocr(self, raw):
        try:
            payload = self._body(raw)
            image = base64.b64decode(payload.get("image_base64", ""))
            mime = payload.get("mime") or "image/png"
        except Exception as exc:
            self._json(400, {"ok": False, "text": str(exc)})
            return
        self._finish_ocr(image, mime)

    def _speak(self, raw):
        try:
            payload = self._body(raw)
            workspace = ROOT / "sessions" / "web"
            workspace.mkdir(parents=True, exist_ok=True)
            result = speak({"text": payload.get("text", "")}, {"workspace": workspace})
            if not result.get("ok"):
                self._json(500, result)
                return
            audio = Path(result["path"]).read_bytes()
            self.send_response(200)
            self.send_header("content-type", "audio/wav")
            self.send_header("content-length", str(len(audio)))
            self.end_headers()
            self.wfile.write(audio)
        except Exception as exc:
            self._json(500, {"ok": False, "text": str(exc)})

    def _chat(self, raw):
        try:
            payload = self._body(raw)
        except json.JSONDecodeError:
            self._json(400, {"ok": False, "text": "Bad JSON."})
            return
        message = str(payload.get("message", "")).strip()
        if not message:
            self._json(400, {"ok": False, "text": "Say something first."})
            return
        conversation_id = str(payload.get("conversationId") or "").strip() or uuid.uuid4().hex
        if payload.get("reset"):
            with CONVERSATION_LOCK:
                CONVERSATIONS[conversation_id] = []
            self._json(200, {"ok": True, "conversationId": conversation_id, "messages": []})
            return
        with CONVERSATION_LOCK:
            history = list(CONVERSATIONS.get(conversation_id, []))
        self.send_response(200)
        self.send_header("content-type", "text/event-stream; charset=utf-8")
        self.send_header("cache-control", "no-cache")
        self.send_header("connection", "close")
        self.end_headers()

        def push(event, data):
            block = f"event: {event}\ndata: {json.dumps(data)}\n\n".encode()
            self.wfile.write(block)
            self.wfile.flush()

        try:
            result = run_turn(
                message,
                history=history,
                on_status=lambda text: push("status", text),
            )
            with CONVERSATION_LOCK:
                CONVERSATIONS[conversation_id] = result["history"]
            push(
                "reply",
                {
                    "text": result["text"],
                    "called": result["called"],
                    "conversationId": conversation_id,
                },
            )
        except Exception as exc:
            push("error", {"text": str(exc)})

    def _json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def warm():
    for name, start in (
        ("speech-to-text", whisper_engine),
        ("ocr", ocr_engine),
        ("chat model", load_model),
    ):
        try:
            start()
            print(f"[web] {name} is ready")
        except Exception as exc:
            print(f"[web] {name}: {exc}")


def main():
    threading.Thread(target=warm, daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Open http://{HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()
