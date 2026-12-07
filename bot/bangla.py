"""Turn romanized Bangla from Whisper into Bengali letters.

Whisper's small multilingual model often writes Bangla in Latin script.
This decoder reads that spelling the way a phonetic keyboard does.
"""

import re

_CONSONANTS = (
    ("kh", "খ"),
    ("gh", "ঘ"),
    ("chh", "ছ"),
    ("ch", "চ"),
    ("jh", "ঝ"),
    ("th", "থ"),
    ("dh", "ধ"),
    ("ph", "ফ"),
    ("bh", "ভ"),
    ("sh", "শ"),
    ("ng", "ং"),
    ("ny", "ঞ"),
    ("k", "ক"),
    ("g", "গ"),
    ("j", "জ"),
    ("t", "ত"),
    ("d", "দ"),
    ("n", "ন"),
    ("p", "প"),
    ("f", "ফ"),
    ("b", "ব"),
    ("m", "ম"),
    ("z", "জ"),
    ("r", "র"),
    ("l", "ল"),
    ("s", "স"),
    ("h", "হ"),
    ("y", "য়"),
    ("w", "ব"),
    ("v", "ভ"),
    ("q", "ক"),
)

# sign when a consonant is waiting, full letter at the start of a syllable
_VOWELS = (
    ("ou", "ৌ", "ঔ"),
    ("oi", "ৈ", "ঐ"),
    ("ee", "ী", "ঈ"),
    ("oo", "ূ", "ঊ"),
    ("aa", "া", "আ"),
    ("a", "া", "আ"),
    ("i", "ি", "ই"),
    ("u", "ু", "উ"),
    ("e", "ে", "এ"),
    ("o", "ো", "ও"),
)


def _decode_word(word):
    text = word.lower()
    out = []
    pending = False
    index = 0
    while index < len(text):
        vowel = next((item for item in _VOWELS if text.startswith(item[0], index)), None)
        if vowel is not None:
            key, sign, letter = vowel
            out.append(sign if pending else letter)
            pending = False
            index += len(key)
            continue
        consonant = next(
            (item for item in _CONSONANTS if text.startswith(item[0], index)),
            None,
        )
        if consonant is not None:
            key, letter = consonant
            if letter == "ং":
                out.append(letter)
                pending = False
            else:
                if pending:
                    out.append("্")
                out.append(letter)
                pending = True
            index += len(key)
            continue
        out.append(text[index])
        pending = False
        index += 1
    return "".join(out)


def to_bangla(text):
    """Decode Latin-letter Bangla. Text that is already Bengali is unchanged."""
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return text
    latin = sum(1 for char in letters if "a" <= char.lower() <= "z")
    if latin < len(letters) / 2:
        return text
    parts = re.findall(r"[A-Za-z']+|[^A-Za-z']+", text)
    return "".join(_decode_word(part) if part[:1].isalpha() else part for part in parts)
