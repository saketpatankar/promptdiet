"""Dependency-free token estimator.

This is an *approximation* (typically within ~10-20% of real BPE tokenizers for
English text and code). It is good enough to compare "before" and "after" of a
prompt, which is what promptdiet needs. For billing-grade numbers, use your
provider's tokenizer.
"""

import math
import re

_TOKEN_RE = re.compile(r"[^\W\d_]+|\d+|\s+|[^\w\s]|_")


def estimate_tokens(text: str) -> int:
    n = 0
    for m in _TOKEN_RE.finditer(text):
        s = m.group()
        if s.isspace():
            # A single space usually merges into the next word token.
            # Newline runs and long indentation runs cost about one token.
            if "\n" in s or len(s) > 1:
                n += 1
        elif s[0].isdigit():
            n += math.ceil(len(s) / 3)
        elif s[0].isalpha():
            n += max(1, math.ceil(len(s) / 5))
        else:
            n += 1
    return n
