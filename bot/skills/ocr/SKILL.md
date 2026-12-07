---
name: ocr
description: Read text from an image with MiniCPM-OCR. Use when the user gives an image path and asks what it says, or asks for OCR.
---

# OCR

MiniCPM-OCR reads one image. The weights are `models/ocr/MiniCPM-OCR-1_0-Q4_K_M.gguf` and `models/ocr/mmproj-model-f16-4x.gguf`.

1. Call `read_image` only with the image path written in the user's latest message.
2. Answer with the `text` field from the tool. Do not invent words that are not in that field.
3. If `ok` is false, say the tool message and stop.
4. On a later turn, if the user asks what the image said, use the text you already reported. Do not call `read_image` again.
