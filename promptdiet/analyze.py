"""Find token waste in a prompt or an agent transcript."""

import json
import re
from dataclasses import dataclass, field, asdict
from typing import List

from .tokens import estimate_tokens
from .trim import FENCE_RE, MIN_DUP_CHARS, _norm, trim

# Phrases that add tokens but rarely change model behaviour. Reported, never auto-removed.
FILLER = [
    r"\bI would like you to\b",
    r"\bI want you to\b",
    r"\bplease note that\b",
    r"\bit is important to note that\b",
    r"\bit is (?:very |extremely )?important that you\b",
    r"\bmake sure (?:that )?you\b",
    r"\bin order to\b",
    r"\bas an AI (?:language )?model\b",
    r"\byou are a helpful(?:,)? (?:AI )?assistant\b",
    r"\bfeel free to\b",
    r"\bat the end of the day\b",
    r"\bdo not hesitate to\b",
]
FILLER_RE = re.compile("|".join(FILLER), re.I)
BLOB_RE = re.compile(r"[A-Za-z0-9+/=]{200,}")


@dataclass
class Finding:
    kind: str
    message: str
    tokens: int  # estimated tokens involved (not additive across findings)


@dataclass
class Report:
    tokens_before: int
    tokens_after: int
    findings: List[Finding] = field(default_factory=list)
    heaviest: List[dict] = field(default_factory=list)

    @property
    def saved(self) -> int:
        return self.tokens_before - self.tokens_after

    @property
    def saved_pct(self) -> float:
        return 100.0 * self.saved / self.tokens_before if self.tokens_before else 0.0

    def to_dict(self):
        d = asdict(self)
        d["saved"], d["saved_pct"] = self.saved, round(self.saved_pct, 2)
        return d


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        bits = []
        for b in content:
            if isinstance(b, str):
                bits.append(b)
            elif isinstance(b, dict):
                bits.append(str(b.get("text") or b.get("content") or json.dumps(b)))
        return "\n".join(bits)
    return json.dumps(content) if content is not None else ""


def load_text(raw: str, name: str = "") -> tuple:
    """Return (text, per_message_list). JSONL chat transcripts are flattened."""
    if name.endswith(".jsonl"):
        msgs, chunks = [], []
        for n, line in enumerate(raw.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            role = obj.get("role", "?") if isinstance(obj, dict) else "?"
            body = _content_text(obj.get("content") if isinstance(obj, dict) else obj)
            chunks.append(f"[{role}]\n{body}")
            msgs.append({"index": n, "role": role, "tokens": estimate_tokens(body)})
        return "\n\n".join(chunks), msgs
    return raw, []


def analyze_text(text: str, messages=None) -> Report:
    before = estimate_tokens(text)
    after = estimate_tokens(trim(text))
    rep = Report(before, after)

    prose = "".join(p for i, p in enumerate(FENCE_RE.split(text)) if i % 2 == 0)

    # 1. duplicate paragraphs
    seen, dup_tokens, dup_count = set(), 0, 0
    for par in re.split(r"\n{2,}", prose):
        key = _norm(par)
        if len(key) < MIN_DUP_CHARS:
            continue
        if key in seen:
            dup_tokens += estimate_tokens(par)
            dup_count += 1
        seen.add(key)
    if dup_count:
        rep.findings.append(Finding("duplicate-paragraph",
                                    f"{dup_count} repeated paragraph(s) (auto-trimmable)", dup_tokens))

    # 2. whitespace bloat
    ws = len(re.findall(r"[ \t]+$", prose, re.M)) + len(re.findall(r"\n{3,}", prose))
    if ws:
        rep.findings.append(Finding("whitespace",
                                    f"{ws} trailing-space / excess-blank-line spot(s) (auto-trimmable)", 0))

    # 3. pretty-printed JSON
    for m in re.finditer(r"```json\n(.*?)```", text, re.S):
        body = m.group(1)
        try:
            mini = json.dumps(json.loads(body), separators=(",", ":"), ensure_ascii=False)
        except ValueError:
            continue
        saved = estimate_tokens(body) - estimate_tokens(mini)
        if saved > 5:
            rep.findings.append(Finding("pretty-json",
                                        "pretty-printed JSON block could be minified (auto-trimmable)", saved))

    # 4. filler phrases (flag only)
    fillers = FILLER_RE.findall(prose)
    if fillers:
        rep.findings.append(Finding("filler",
                                    f"{len(fillers)} filler phrase(s), e.g. \"{fillers[0]}\" (review by hand)",
                                    sum(estimate_tokens(f) for f in fillers)))

    # 5. blobs
    blobs = BLOB_RE.findall(text)
    if blobs:
        rep.findings.append(Finding("blob",
                                    f"{len(blobs)} base64-like blob(s); send by reference instead of inline",
                                    sum(estimate_tokens(b) for b in blobs)))

    # 6. heaviest transcript messages
    if messages:
        rep.heaviest = sorted(messages, key=lambda m: -m["tokens"])[:5]
        total = sum(m["tokens"] for m in messages) or 1
        top = rep.heaviest[0]
        if top["tokens"] / total > 0.4:
            rep.findings.append(Finding("heavy-message",
                                        f"message #{top['index']} ({top['role']}) is "
                                        f"{100 * top['tokens'] // total}% of the transcript", top["tokens"]))
    return rep
