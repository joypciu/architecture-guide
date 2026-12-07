# Folder jobs

| Path | Job |
| --- | --- |
| `bot/agent.py` | Model repo, token cap, step cap. |
| `bot/instructions.md` | Prompt that is present on every turn. |
| `bot/loop.py` | The turn loop. Loads prompt, calls the model, runs the action. |
| `bot/tools/` | Typed actions. One file, one tool. `read_image` and `speak` are two of them. |
| `bot/skills/` | Procedures loaded only when the model asks. `ocr` and `speak` are two of them. |
| `bot/mcp_connections/glossary_server.py` | A separate process. The loop talks to it over stdin and stdout. |
| `bot/subagents/glossary-coach/` | A second prompt. The parent delegates a definition here. |
| `bot/hooks/trace.py` | Writes a log line. It does not edit the reply. |
| `bot/sandbox/workspace/` | Files copied into each new session before the turn. |
| `evals/smoke.py` | Checks that a tour calls `map_architecture`. |

## What owns the decision

Code owns the tool result, the file copy, and the log line.
The model owns the next action and the wording of the final answer.
