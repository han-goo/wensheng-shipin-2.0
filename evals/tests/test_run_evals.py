import builtins
import importlib.util
import json
import os
import unittest
from pathlib import Path
from unittest import mock

MODULE_PATH = Path(__file__).resolve().parents[1] / "run_evals.py"
SPEC = importlib.util.spec_from_file_location("run_evals", MODULE_PATH)
run_evals = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(run_evals)


class ParseVerdictTests(unittest.TestCase):
    def test_parses_plain_json_and_numeric_score(self):
        score, fails = run_evals.parse_verdict('{"score": "8", "fails": []}')
        self.assertEqual(score, 8)
        self.assertEqual(fails, [])

    def test_parses_fenced_json_with_surrounding_text(self):
        raw = 'Judge result:\n```json\n{"passes": [1, 2], "fails": [{"n": 3, "why": "missing"}]}\n```'
        score, fails = run_evals.parse_verdict(raw)
        self.assertEqual(score, 2)
        self.assertEqual(fails[0]["n"], 3)

    def test_invalid_json_is_not_a_pass(self):
        with self.assertRaises(json.JSONDecodeError):
            run_evals.parse_verdict("not json")

    def test_invalid_score_is_not_a_pass(self):
        with self.assertRaises(ValueError):
            run_evals.parse_verdict('{"score": "unknown", "fails": []}')


class DependencyTests(unittest.TestCase):
    def test_missing_api_key_is_the_only_skip_path(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            with self.assertRaises(SystemExit) as raised:
                run_evals.main()
        self.assertEqual(raised.exception.code, 0)

    def test_missing_sdk_raises_when_eval_is_configured(self):
        real_import = builtins.__import__

        def import_without_openai(name, *args, **kwargs):
            if name == "openai":
                raise ImportError("blocked for test")
            return real_import(name, *args, **kwargs)

        with mock.patch("builtins.__import__", side_effect=import_without_openai):
            with self.assertRaisesRegex(RuntimeError, "openai package is required"):
                run_evals.load_openai()


if __name__ == "__main__":
    unittest.main()
