---
name: architecture-tour
description: Walks the user through this agent's folders and the order of one turn. Use when the user asks how the agent is built, what a file does, or for an architecture tour.
---

# Architecture tour

Load this skill after `map_architecture` returns. Do not describe a folder that the tool did not list.

## Order of one turn

1. The loop reads `bot/instructions.md`. That text is on every turn.
2. The loop shows skill descriptions only. It does not show this file until you choose `action: skill`.
3. You pick a tool, a skill, a subagent, or a final answer.
4. A tool runs in code and returns JSON. You do not invent that JSON.
5. `bot/hooks/trace.py` records the turn. It cannot change your answer.
6. The session workspace starts as a copy of `bot/sandbox/workspace/`.

## How to answer

Use the tool result as the list of files. For each file the user asked about, give one sentence: the path, then the job. Stop after the files they asked about.
