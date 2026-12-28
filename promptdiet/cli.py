import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .analyze import analyze_text, load_text
from .trim import trim

# Illustrative placeholders, NOT real vendor prices. Pass --price with your own number.
DEFAULT_PRICE_PER_MTOK = 3.00


def _read(path: str):
    if path == "-":
        return sys.stdin.read(), ""
    return Path(path).read_text(encoding="utf-8"), path


def _money(x: float) -> str:
    return f"${x:,.2f}" if x >= 0.01 else f"${x:.5f}"


def _print_report(rep, price, calls):
    print(f"tokens (est.)  before: {rep.tokens_before:>8,}   after trim: {rep.tokens_after:>8,}"
          f"   saved: {rep.saved:,} ({rep.saved_pct:.1f}%)")
    per_call = rep.saved * price / 1_000_000
    print(f"input price    {_money(price)} / 1M tokens -> saves {_money(per_call)} per call"
          f", {_money(per_call * calls)} over {calls:,} calls")
    if rep.findings:
        print("\nfindings")
        for f in rep.findings:
            print(f"  - [{f.kind}] {f.message}  (~{f.tokens:,} tok)")
    else:
        print("\nno waste found, nice and lean.")
    if rep.heaviest:
        print("\nheaviest messages")
        for m in rep.heaviest:
            print(f"  #{m['index']:<4} {m['role']:<10} {m['tokens']:>7,} tok")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="promptdiet",
                                description="Find and trim token waste in prompts and agent transcripts.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("file", help="prompt/markdown/text/.json/.jsonl file, or - for stdin")
        sp.add_argument("--price", type=float, default=DEFAULT_PRICE_PER_MTOK,
                        help="input price in USD per 1M tokens (default: %(default)s, a placeholder)")
        sp.add_argument("--calls", type=int, default=1000, help="calls to project savings over (default 1000)")

    a = sub.add_parser("analyze", help="report waste and projected savings")
    common(a)
    a.add_argument("--json", action="store_true", help="machine-readable output")
    a.add_argument("--max-waste", type=float, metavar="PCT",
                   help="exit 1 if trimmable waste exceeds PCT percent (for CI)")

    t = sub.add_parser("trim", help="write a trimmed copy (meaning-preserving)")
    common(t)
    t.add_argument("-o", "--output", help="output file (default: stdout)")

    args = p.parse_args(argv)
    raw, name = _read(args.file)
    text, msgs = load_text(raw, name)

    if args.cmd == "analyze":
        rep = analyze_text(text, msgs)
        if args.json:
            print(json.dumps(rep.to_dict(), indent=2))
        else:
            _print_report(rep, args.price, args.calls)
        if args.max_waste is not None and rep.saved_pct > args.max_waste:
            print(f"\nFAIL: {rep.saved_pct:.1f}% trimmable waste > {args.max_waste}% budget", file=sys.stderr)
            return 1
        return 0

    result = trim(text)
    if args.output:
        Path(args.output).write_text(result, encoding="utf-8")
        rep = analyze_text(text, msgs)
        print(f"wrote {args.output}: saved ~{rep.saved:,} tokens ({rep.saved_pct:.1f}%)", file=sys.stderr)
    else:
        sys.stdout.write(result)
    return 0
