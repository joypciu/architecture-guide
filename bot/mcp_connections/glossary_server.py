"""Local stdio server. One JSON object per line in, one JSON object per line out.

This is the same shape as a small MCP stdio process: the model does not import
this file. The loop starts it and sends a request.
"""

import json
import sys

TERMS = {
    "skill": "A markdown procedure. The model sees the description first and loads the body only when the task needs it.",
    "tool": "A typed action. Code runs it and returns JSON. The model does not invent the result.",
    "hook": "Code that watches a session event after it is recorded. It cannot change the reply.",
    "subagent": "A child prompt. The parent delegates one question, then uses the child's answer.",
    "sandbox": "The seed folder copied into a new session workspace before the first turn.",
    "instruction": "The prompt file that is included on every turn.",
}


def handle(req):
    method = req.get("method")
    if method == "tools/list":
        return {
            "tools": [
                {
                    "name": "define_term",
                    "description": "Define one architecture word: skill, tool, hook, subagent, sandbox, or instruction.",
                }
            ]
        }
    if method == "tools/call":
        term = str(req.get("arguments", {}).get("term", "")).strip().lower()
        text = TERMS.get(term)
        if text is None:
            return {"isError": True, "text": f"Unknown term: {term}. Known: {', '.join(TERMS)}"}
        return {"isError": False, "term": term, "text": text}
    return {"isError": True, "text": f"Unknown method: {method}"}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            req = {"method": ""}
        sys.stdout.write(json.dumps(handle(req)) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
