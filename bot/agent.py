"""Run settings.

The file from openbmb/MiniCPM5-2B-DSpark-GGUF is a draft model. llama.cpp
uses it to speed up MiniCPM5-2B. The Q4 file is the model that writes text.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TARGET_REPO = "openbmb/MiniCPM5-2B-GGUF"
TARGET_FILE = "MiniCPM5-2B-Q4_K_M.gguf"
DRAFT_REPO = "openbmb/MiniCPM5-2B-DSpark-GGUF"
DRAFT_FILE = "MiniCPM5-2.6B-DSpark.gguf"

MODEL_DIR = ROOT / "models" / "minicpm5"
TARGET_PATH = MODEL_DIR / TARGET_FILE
DRAFT_PATH = MODEL_DIR / DRAFT_FILE

LLAMA_DIR = ROOT / "bin" / "llama"
LLAMA_SERVER = LLAMA_DIR / "llama-server"

OCR_REPO = "openbmb/MiniCPM-OCR-1.0-gguf"
OCR_DIR = ROOT / "models" / "ocr"
OCR_FILE = "MiniCPM-OCR-1_0-Q4_K_M.gguf"
OCR_MMPROJ_FILE = "mmproj-model-f16-4x.gguf"
OCR_PATH = OCR_DIR / OCR_FILE
OCR_MMPROJ = OCR_DIR / OCR_MMPROJ_FILE

SPEECH_REPO = "Zyphra/ZONOS3-Mini"
SPEECH_DIR = ROOT / "models" / "zonos3"
SPEECH_BACKBONE_FILE = "gguf/backbone-ptq.gguf"
SPEECH_DECODER_FILE = "gguf/zac-keep2.gguf"
SPEECH_VOICE_FILE = "gguf/voices/English/Wyatt_en-American_M_1.embedding.npy"
SPEECH_BACKBONE = SPEECH_DIR / "gguf" / "backbone-ptq.gguf"
SPEECH_DECODER = SPEECH_DIR / "gguf" / "zac-keep2.gguf"
SPEECH_VOICE = SPEECH_DIR / "gguf" / "voices" / "English" / "Wyatt_en-American_M_1.embedding.npy"

WHISPER_DIR = ROOT / "bin" / "whisper.cpp"
WHISPER_MODEL = ROOT / "models" / "whisper" / "ggml-base.bin"
BANGLA_WHISPER_REPO = "Da4ThEdge/whisper-base-banglabridge"
BANGLA_WHISPER_DIR = ROOT / "models" / "whisper" / "bangla"


def llama_server_path():
    """The release archive may nest the binary one folder down."""
    if LLAMA_SERVER.is_file():
        return LLAMA_SERVER
    matches = sorted(LLAMA_DIR.rglob("llama-server"))
    if matches:
        return matches[0]
    return LLAMA_SERVER


def mtmd_cli_path():
    return llama_server_path().with_name("llama-mtmd-cli")


def whisper_server_path():
    if not WHISPER_DIR.is_dir():
        return None
    matches = sorted(WHISPER_DIR.rglob("whisper-server"))
    binaries = [path for path in matches if path.is_file() and os.access(path, os.X_OK)]
    return binaries[0] if binaries else None


def zonos_cli_path():
    direct = [
        ROOT / "bin" / "ZONOS3" / "servers" / "ggml" / "build" / "zonos3-cli",
        ROOT / "bin" / "zonos3" / "zonos3-cli",
        Path("/usr/local/bin/zonos3-cli"),
    ]
    for path in direct:
        if path.is_file():
            return path
    matches = sorted((ROOT / "bin").rglob("zonos3-cli"))
    return matches[0] if matches else None

MAX_NEW_TOKENS = 160
MAX_STEPS = 6
CONTEXT = 4096
