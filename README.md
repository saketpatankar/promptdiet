# promptdiet

**Find and trim token waste in your prompts and agent transcripts. Zero dependencies, MIT licensed.**

Every repeated paragraph, pretty-printed JSON blob, and "I would like you to" in a system prompt is paid for on *every single call*. `promptdiet` shows you how much, then removes the safe part for you.

```
$ promptdiet analyze examples/bloated_prompt.md --calls 100000

tokens (est.)  before:      306   after trim:      218   saved: 88 (28.8%)
input price    $3.00 / 1M tokens -> saves $0.00026 per call, $26.40 over 100,000 calls

findings
  - [duplicate-paragraph] 2 repeated paragraph(s) (auto-trimmable)  (~71 tok)
  - [whitespace] 5 trailing-space / excess-blank-line spot(s) (auto-trimmable)  (~0 tok)
  - [pretty-json] pretty-printed JSON block could be minified (auto-trimmable)  (~17 tok)
  - [filler] 7 filler phrase(s), e.g. "You are a helpful assistant" (review by hand)  (~32 tok)
```

## Install

```bash
pip install git+https://github.com/saketpatankar/promptdiet   # or just clone and run: python -m promptdiet
```

Python 3.11+, standard library only.

## Use

```bash
promptdiet analyze prompt.md                 # report waste + projected savings
promptdiet analyze chat.jsonl                # agent/chat transcript: also lists the heaviest messages
promptdiet analyze prompt.md --json          # machine-readable
promptdiet analyze prompt.md --max-waste 10  # exit 1 if >10% is trimmable (use in CI)
promptdiet trim prompt.md -o prompt.lean.md  # write a trimmed copy
cat prompt.md | promptdiet analyze -         # stdin works too
```

Set your own price with `--price <USD per 1M input tokens>` and volume with `--calls`. The default price is a **placeholder**, not any vendor's real rate.

## What `trim` changes (and what it never does)

Changes, all meaning-preserving:

- strips trailing whitespace and collapses 3+ blank lines (outside code fences)
- removes exact duplicate paragraphs of 40+ characters (case/whitespace-insensitive, first copy kept)
- minifies JSON in ```` ```json ```` fences and whole-document JSON

Never: rewrites your wording, touches code inside fences (except JSON), or dedupes short lines. Filler phrases and base64 blobs are *reported* for you to fix by hand.

## Transcripts

`.jsonl` files with one `{"role": ..., "content": ...}` object per line (string content or a list of `{"text": ...}` blocks) are flattened, so duplicated tool output and one runaway message dominating the context both show up.

## Gate prompt bloat in CI

```yaml
- run: python -m promptdiet analyze prompts/system.md --max-waste 5
```

## Accuracy

Token counts come from a built-in heuristic estimator, typically within roughly 10-20% of real tokenizers. That is plenty for before/after comparison and budgeting; use your provider's tokenizer for billing-grade numbers.

## Develop

```bash
python -m unittest discover -s tests -v
```

Ideas welcome: exact tokenizer plug-ins, more detectors (repeated tool schemas, stale conversation turns), a GitHub Action.

## License

MIT
