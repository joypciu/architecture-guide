# Architecture Guide

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![llama.cpp](https://img.shields.io/badge/llama.cpp-CPU%20only-0e7490) ![Model](https://img.shields.io/badge/MiniCPM5--2B-Q4%20GGUF-334155)

**Every piece of a hosted agent, small enough to read in one sitting, running on your own CPU.**

Instructions, an on-demand skill, JSON tools, a second tool process over stdio, a subagent, an observe-only hook, and a sandbox seed: the same parts production agents use, each in one short file, with a smoke test and an end-to-end check.

A small agent you can read from top to bottom. It answers questions about its own files. The model that writes is [MiniCPM5-2B Q4](https://huggingface.co/openbmb/MiniCPM5-2B-GGUF). [MiniCPM5-2B-DSpark](https://huggingface.co/openbmb/MiniCPM5-2B-DSpark-GGUF) is the draft file llama.cpp uses beside it. Both files land in `models/minicpm5/`.

The layout uses the same ideas as a hosted agent: an always-on prompt, a skill that loads on demand, tools that return JSON, a child prompt, an observe-only log, and a seed file for each session.

## Read in this order

1. `bot/instructions.md` — what the model sees on every turn.
2. `bot/loop.py` — what happens after you send a message.
3. `bot/tools/map_architecture.py` — a tool that runs in this process.
4. `bot/skills/architecture-tour/SKILL.md` — a procedure the model loads only when it asks.
5. `bot/mcp_connections/glossary_server.py` — a second process. The loop talks to it one JSON line at a time.
6. `bot/subagents/glossary-coach/instructions.md` — a child prompt for one definition.
7. `bot/hooks/trace.py` — writes `logs/<session>.jsonl`. It does not change the answer.
8. `bot/sandbox/workspace/START-HERE.md` — copied into `sessions/<id>/` before the turn.
9. `evals/smoke.py` — checks the pieces, then one real model turn.

## One turn

```text
you
  → instructions.md + tool names + skill descriptions
  → model returns one JSON action
  → tool, skill, or subagent runs
  → model writes the final text
  → hook appends the log
```

Code owns the file copy, the tool JSON, and the log line. The model owns the next action and the wording.

## Run it

From this folder:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/download_model.py
.venv/bin/python -m bot.loop "How are you built?"
.venv/bin/python evals/smoke.py
```

A tour should call `map_architecture`, then load `architecture-tour`. The reply is printed. The call list is printed under it. The full trace is `logs/<session>.jsonl`.

Other prompts:

```bash
.venv/bin/python -m bot.loop "What is in the session workspace?"
.venv/bin/python -m bot.loop "Define the word hook."
.venv/bin/python -m bot.loop "Teach me the word skill in a bit more depth."
```

## Model

`bot/agent.py` names the chat GGUF files, the OCR GGUF files, and the ZONOS3-Mini speech files. `scripts/download_model.py` downloads them.

The chat loop starts `llama-server` with the Q4 file as `-m` and the DSpark file as `-md`. CPU only (`-ngl 0`). The server log is `logs/llama-server.log`.

`read_image` runs MiniCPM-OCR on one image. `speak` runs ZONOS3-Mini, which writes a wav file from text. That model does not transcribe a recording. The CLI is `bin/ZONOS3/servers/ggml/build/zonos3-cli`.

Run the full check with `evals/e2e.py`. It checks the tools, reads `evals/fixtures/hello.png`, writes a wav, then asks the chat model for a tour, the session file, a glossary word, the image text, and a spoken sentence.

Open the page with:

```bash
.venv/bin/python web/server.py
```

Then go to http://127.0.0.1:8787. Speech uses Whisper and stays loaded, so a later recording comes back in about a second. The first start loads speech, then the image reader, then the chat model.

The file map in `map_architecture` is the accurate list. The model writes the sentences. On a tour it calls that tool, then answers in its own words. Open `logs/<session>.jsonl` to see each action.

The same pieces a hosted agent SDK gives you (instructions, skill, tools, stdio tool process, subagent, hook, sandbox seed, smoke check), running open Hugging Face weights on your machine.
