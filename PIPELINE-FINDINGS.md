# Pipeline findings

## After the fix

A second seven-turn chat on one session, 15:56, is in `logs/multiturn-run.json`.

| Turn | Seconds | Tools | Result |
| --- | --- | --- | --- |
| How are you built? | 64.1 | `map_architecture` | Named the real files, including the page and the engines. |
| What does `bot/loop.py` do? | 7.7 | none | Used the earlier answer. Did not call the image reader. |
| Read `evals/fixtures/hello.png` | 16.8 | `read_image` | "HELLO". |
| What did the image say? | 2.6 | none | "HELLO". |
| Which file reads images? | 3.1 | none | `bot/tools/read_image.py`. |
| Skill vs tool vs hook, no tools | 8.0 | none | All three definitions were right. |
| What was the first thing I asked? | 3.6 | none | Quoted the first question. |

The page keeps that thread. **New chat** starts another one. Older turns are shortened once the thread gets long, so a long chat still fits.

Image reading of the sample was 0.1 seconds. The short synthetic "Hello." clip is still heard as "Hello, I'm Tha. Hello." A full sentence still round-trips exactly. That miss is the clip, not a lost conversation.

The notes below are the first run, kept so the original failures stay visible.

## First run

Run on 7 Dec 2026, 14:36–14:40, against the page already running at `http://127.0.0.1:8787`. Speech, image reading, and chat were already loaded. Raw replies are in `logs/pipeline-run.json`.

## Long chat

Six messages were sent the way the page sends them. Each message starts a new session. The page does not send earlier turns back to the model.

| Turn | Ask | Seconds | Tools called | What happened |
| --- | --- | --- | --- | --- |
| 1 | How are you built? Name the real files. | 86.9 | `map_architecture`, `read_seed` | Good file list from the map. Also read the session seed, which the question did not ask for. |
| 2 | From your last answer, what does `bot/loop.py` do? | 43.1 | `read_image`, `map_architecture`, `read_seed` | Did not use the previous answer. Called the image reader with no picture. The reply is a circle: the loop "turns the agent's turn into a loop." |
| 3 | Define hook in one sentence. | 14.1 | `define_term` | Correct. A hook watches a recorded event and cannot change the reply. |
| 4 | What file is copied into a new session? | 37.7 | `read_seed` | Correct. `START-HERE.md`, copied from `bot/sandbox/workspace/`. |
| 5 | Explain skill vs tool vs hook, and do not call tools. | 16.6 | none | Refused. It said it cannot explain those words without calling tools. |
| 6 | List the steps of one turn, then stop. | 14.2 | none | A generic four-step list. It skips the skill load, the session copy, and the hook. |

Chat total: about 213 seconds for six turns. The fast turns are the ones that call one tool or none. The slow turns are the ones that call two or three tools.

### Chat problems to work on

1. **No memory.** A follow-up cannot see the last answer. `web/server.py` calls `run_turn` with only the new message, and `run_turn` creates a new session every time.
2. **Wrong tool on a follow-up.** Turn 2 called `read_image` for a question about `bot/loop.py`. That adds a failed or empty image read and about half a minute.
3. **The map is behind the page.** Turn 1 listed the bot files from `map_architecture`. It did not mention `web/server.py`, `bot/engines.py`, or Whisper. Those are how the page actually runs.
4. **Instructions block a plain answer.** Turn 5 followed the rule that the first reply is a tool call, then stopped instead of answering. A user who says "just explain it" gets a refusal.
5. **One turn is described too loosely.** Turn 6 missed the real order: instructions, one action, tool or skill or subagent, then the hook log.
6. **Status stays on "Thinking".** The page only hears one status event, sent before the first model call. It does not say which tool is running during an 87 second turn.

## Text pipelines

| Pipeline | Input | Seconds | Result |
| --- | --- | --- | --- |
| Text to speech | "The quick brown fox jumps over the lazy dog." | 37.8 | Wav, 423,404 bytes. Voice is Wyatt. |
| Speech back to text | That same wav | 1.1 | Exact sentence. |
| Speech to text | Older clip that only says "Hello." | 0.8 | "Hello, I'm Tha. Hello." |
| Image to text | `evals/fixtures/hello.png` | 0.6 | `HELLO` |

The clear sentence survived a full round trip. The short "Hello." clip did not. Whisper is fast once it is loaded. Zonos is the slow text step: one sentence took 38 seconds on this CPU.

### Text problems to work on

1. **Short or unclear audio is misheard.** A one-word clip gained extra words. A full sentence was exact. The next test should use a real microphone recording, not only synthetic speech.
2. **Speaking is too slow for the page.** 38 seconds before the user hears one sentence. The model stays loaded, so this is generation time, not startup.
3. **Image reading is in good shape when warm.** 0.6 seconds for the sample. This run did not try a photo, a scan, or a page of small type.

## What is solid

- Health reported speech, image reading, and chat all ready.
- Hook definition and the session seed file are reliable.
- A known sentence goes out as speech and comes back as the same text.
- The sample image reads as `HELLO`.

## Suggested order

1. Keep one chat session on the page and send the earlier turns with the new message.
2. Stop `read_image` unless the user gave an image path.
3. Add the page files to `map_architecture`.
4. Let a "do not use tools" request answer from the skill text already in the prompt.
5. Send a status event for each tool so a long turn does not look stuck.
6. Record a real voice sample and compare it with the "Hello." miss.
