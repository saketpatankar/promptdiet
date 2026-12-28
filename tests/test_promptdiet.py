import json
import unittest

from promptdiet.analyze import analyze_text, load_text
from promptdiet.cli import main
from promptdiet.tokens import estimate_tokens
from promptdiet.trim import trim

PARA = "Always cite the file and line number for every issue you raise in review."


class TokenTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(estimate_tokens(""), 0)

    def test_monotonic(self):
        self.assertLess(estimate_tokens("hello"), estimate_tokens("hello world, how are you today?"))

    def test_rough_scale(self):
        n = estimate_tokens("The quick brown fox jumps over the lazy dog.")
        self.assertTrue(8 <= n <= 14, n)


class TrimTests(unittest.TestCase):
    def test_dedupes_paragraphs_keeps_first(self):
        out = trim(f"{PARA}\n\nOther text here.\n\n{PARA.upper()}\n\nEnd.")
        self.assertEqual(out.count("Always cite"), 1)
        self.assertIn("Other text here.", out)
        self.assertTrue(out.endswith("End."))

    def test_short_paragraphs_never_deduped(self):
        out = trim("Yes.\n\nYes.\n\nYes.")
        self.assertEqual(out.count("Yes."), 3)

    def test_collapses_blank_lines_and_trailing_space(self):
        self.assertEqual(trim("a  \n\n\n\n\nb"), "a\n\nb")

    def test_code_fence_untouched(self):
        code = "```python\ndef f():   \n\n\n\n    return 1\n```"
        self.assertEqual(trim(code), code)

    def test_duplicate_inside_code_not_removed(self):
        code = f"```\n{PARA}\n\n{PARA}\n```"
        self.assertEqual(trim(code), code)

    def test_json_fence_minified_and_equivalent(self):
        obj = {"a": [1, 2, {"b": "c"}], "d": None}
        text = "x\n\n```json\n" + json.dumps(obj, indent=4) + "\n```\n"
        out = trim(text)
        self.assertNotIn("    ", out)
        body = out.split("```json\n")[1].split("\n```")[0]
        self.assertEqual(json.loads(body), obj)

    def test_invalid_json_fence_left_alone(self):
        text = "```json\n{ not json }\n```"
        self.assertEqual(trim(text), text)

    def test_whole_document_json(self):
        self.assertEqual(trim('{\n  "a": 1\n}'), '{"a":1}')

    def test_idempotent(self):
        text = f"{PARA}\n\n\n\n{PARA}\n\nTail  \n"
        once = trim(text)
        self.assertEqual(trim(once), once)

    def test_never_increases_tokens(self):
        text = f"{PARA}\n\n\n\n{PARA}\n\n```json\n{{\n  \"a\": 1\n}}\n```"
        self.assertLessEqual(estimate_tokens(trim(text)), estimate_tokens(text))


class AnalyzeTests(unittest.TestCase):
    def test_flags_filler_and_duplicates(self):
        rep = analyze_text(f"I would like you to help.\n\n{PARA}\n\n{PARA}")
        kinds = {f.kind for f in rep.findings}
        self.assertIn("filler", kinds)
        self.assertIn("duplicate-paragraph", kinds)
        self.assertGreater(rep.saved, 0)

    def test_clean_prompt_has_no_findings(self):
        rep = analyze_text("Summarize the text in three bullets.")
        self.assertEqual(rep.findings, [])
        self.assertEqual(rep.saved, 0)

    def test_blob_detected(self):
        rep = analyze_text("img: " + "A" * 300)
        self.assertIn("blob", {f.kind for f in rep.findings})

    def test_jsonl_transcript(self):
        rows = [
            {"role": "user", "content": "hi"},
            {"role": "tool", "content": "word " * 500},
            {"role": "assistant", "content": [{"type": "text", "text": "done"}]},
        ]
        raw = "\n".join(json.dumps(r) for r in rows)
        text, msgs = load_text(raw, "t.jsonl")
        self.assertEqual(len(msgs), 3)
        rep = analyze_text(text, msgs)
        self.assertEqual(rep.heaviest[0]["role"], "tool")
        self.assertIn("heavy-message", {f.kind for f in rep.findings})


class CliTests(unittest.TestCase):
    def test_max_waste_gate(self):
        import os
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as fh:
            fh.write(f"{PARA}\n\n{PARA}\n\n{PARA}\n\n{PARA}")
            path = fh.name
        try:
            self.assertEqual(main(["analyze", path, "--max-waste", "1"]), 1)
            self.assertEqual(main(["analyze", path, "--max-waste", "99"]), 0)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
