"""Safe, meaning-preserving prompt trimming.

What it does (and only this):
  * strips trailing whitespace outside code fences
  * collapses 3+ blank lines to one blank line
  * drops exact duplicate paragraphs (case/whitespace-insensitive, >= 40 chars)
  * minifies JSON inside ```json fences, and whole-document JSON

It never rewrites your wording. Filler-phrase findings are reported, not applied.
"""

import json
import re

FENCE_RE = re.compile(r"(```[^\n]*\n.*?```)", re.S)
FENCE_PARTS_RE = re.compile(r"^```([^\n]*)\n(.*?)```$", re.S)
MIN_DUP_CHARS = 40


def _minify_json(s: str):
    try:
        return json.dumps(json.loads(s), separators=(",", ":"), ensure_ascii=False)
    except ValueError:
        return None


def _trim_fence(block: str) -> str:
    m = FENCE_PARTS_RE.match(block)
    if not m:
        return block
    lang, body = m.group(1).strip().lower(), m.group(2)
    if lang == "json":
        mini = _minify_json(body)
        if mini is not None:
            return "```json\n" + mini + "\n```"
    return block


def _norm(par: str) -> str:
    return " ".join(par.lower().split())


def _trim_prose(segment: str, seen: set) -> str:
    segment = "\n".join(line.rstrip() for line in segment.split("\n"))
    tokens = re.split(r"(\n{2,})", segment)  # paragraphs at even idx, separators at odd
    out = []
    drop_next_sep = False
    for i, tok in enumerate(tokens):
        if i % 2 == 1:
            if drop_next_sep:
                drop_next_sep = False
                continue
            out.append("\n\n" if len(tok) > 2 else tok)
            continue
        key = _norm(tok)
        if len(key) >= MIN_DUP_CHARS:
            if key in seen:
                # drop this paragraph and the separator after it
                drop_next_sep = True
                continue
            seen.add(key)
        out.append(tok)
    return "".join(out)


def trim(text: str) -> str:
    whole = _minify_json(text) if text.lstrip()[:1] in "{[" else None
    if whole is not None:
        return whole
    seen: set = set()
    parts = FENCE_RE.split(text)
    out = []
    for i, part in enumerate(parts):
        out.append(_trim_fence(part) if i % 2 == 1 else _trim_prose(part, seen))
    return "".join(out)
