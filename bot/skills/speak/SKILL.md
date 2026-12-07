---
name: speak
description: Turn text into a wav file with ZONOS3-Mini. Use when the user asks to speak, read aloud, or make audio. This model does not transcribe speech.
---

# Speak

ZONOS3-Mini is text-to-speech. It writes a wav file. It does not turn a recording into text.

1. If the user asks you to transcribe audio, say that this model cannot do that.
2. If the user asks you to speak a sentence, call `speak` with that sentence as `text`.
3. Tell the user the `path` from the tool when `ok` is true.
4. If `ok` is false, repeat the tool message. Do not invent a wav path.
