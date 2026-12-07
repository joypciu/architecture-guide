"""Download MiniCPM5 and the llama.cpp server. Safe to run again."""

import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from huggingface_hub import hf_hub_download, snapshot_download

from bot.agent import (
    DRAFT_FILE,
    DRAFT_REPO,
    LLAMA_DIR,
    MODEL_DIR,
    OCR_DIR,
    OCR_FILE,
    OCR_MMPROJ_FILE,
    OCR_REPO,
    SPEECH_BACKBONE_FILE,
    SPEECH_DECODER_FILE,
    SPEECH_DIR,
    SPEECH_REPO,
    SPEECH_VOICE_FILE,
    TARGET_FILE,
    TARGET_REPO,
    BANGLA_WHISPER_DIR,
    BANGLA_WHISPER_REPO,
    llama_server_path,
)

LLAMA_URL = (
    "https://github.com/ggml-org/llama.cpp/releases/download/"
    "b12977/llama-b12977-bin-macos-x64.tar.gz"
)


def fetch_weight(repo, filename, dest):
    dest.mkdir(parents=True, exist_ok=True)
    path = hf_hub_download(
        repo_id=repo,
        filename=filename,
        local_dir=str(dest),
    )
    print(path)


def fetch_llama():
    if llama_server_path().is_file():
        print(llama_server_path())
        return
    LLAMA_DIR.mkdir(parents=True, exist_ok=True)
    archive = LLAMA_DIR / "llama.tar.gz"
    print(f"downloading {LLAMA_URL}")
    urllib.request.urlretrieve(LLAMA_URL, archive)
    with tarfile.open(archive) as tar:
        tar.extractall(LLAMA_DIR)
    archive.unlink()
    binary = llama_server_path()
    if not binary.is_file():
        raise SystemExit("llama-server was not in the archive")
    print(binary)


def main():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    fetch_weight(TARGET_REPO, TARGET_FILE, MODEL_DIR)
    fetch_weight(DRAFT_REPO, DRAFT_FILE, MODEL_DIR)
    fetch_weight(OCR_REPO, OCR_FILE, OCR_DIR)
    fetch_weight(OCR_REPO, OCR_MMPROJ_FILE, OCR_DIR)
    fetch_weight(SPEECH_REPO, SPEECH_BACKBONE_FILE, SPEECH_DIR)
    fetch_weight(SPEECH_REPO, SPEECH_DECODER_FILE, SPEECH_DIR)
    fetch_weight(SPEECH_REPO, SPEECH_VOICE_FILE, SPEECH_DIR)
    print(
        snapshot_download(
            BANGLA_WHISPER_REPO,
            local_dir=str(BANGLA_WHISPER_DIR),
            allow_patterns=["*.json", "*.txt", "model.safetensors", "*.model"],
        )
    )
    fetch_llama()


if __name__ == "__main__":
    main()
