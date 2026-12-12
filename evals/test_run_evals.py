"""离线回归测试。使用内存中的模拟响应，不读取真实密钥，也不发送请求。"""

import json
import os
import re
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import run_evals as runner


def response(content):
    choice = Mock()
    choice.message.content = content
    return Mock(choices=[choice])


def verdict(**changes):
    data = {"score": 10, "passes": list(range(1, len(runner.CHECKLIST) + 1)), "fails": []}
    data.update(changes)
    return json.dumps(data, ensure_ascii=False)


class EvalTests(unittest.TestCase):
    def test_real_skill_and_cases(self):
        skill, cases = runner.load_inputs()
        for path in (runner.ROOT / "references").glob("*.md"):
            with self.subTest(path=path.name):
                self.assertIn(path.read_text(encoding="utf-8").strip(), skill)
        self.assertEqual(len(runner.CHECKLIST), 12)
        self.assertTrue({"animal", "product", "landscape", "person", "abstract"}
                        <= {case["subject_class"] for case in cases})
        self.assertTrue(any("15 秒" in case["input"] for case in cases))

    def test_chinese_examples_match_template_and_rules(self):
        root = runner.ROOT
        rules = (root / "references/default-rules.md").read_text(encoding="utf-8")
        rule_ids = re.findall(r"^\| (R-[A-Z]+-\d+) \|", rules, re.M)
        self.assertTrue(rule_ids)
        self.assertEqual(len(rule_ids), len(set(rule_ids)))
        headers = ["主体与场景", "镜头与运镜", "时间节拍", "声音", "画质与风格", "一致性", "限制"]
        examples = list((root / "examples").glob("*.md"))
        self.assertTrue(examples)
        for path in examples:
            with self.subTest(example=path.name):
                doc = path.read_text(encoding="utf-8")
                used = set(re.findall(r"R-[A-Z]+-\d+", doc))
                self.assertFalse(used - set(rule_ids))
                if path.name == "lighthouse.md":  # 英文输入保留对应的英文输出模板
                    continue
                parts = re.findall(r"^【(.+?)】$", doc, re.M)
                count = 3 if path.name == "character-lock-longform.md" else 1
                self.assertEqual(parts, headers * count)
                for beats in re.findall(r"【时间节拍】(.*?)【声音】", doc, re.S):
                    blocks = re.split(r"^(?:节拍|镜头) \d+ · ", beats, flags=re.M)[1:]
                    self.assertGreaterEqual(len(blocks), 2)
                    for block in blocks:
                        self.assertIn("动作：", block)
                        self.assertIn("声音：", block)
                        self.assertRegex(block, "镜头：|运镜：")

    def test_long_form_continuity(self):
        example = runner.ROOT / "examples/character-lock-longform.md"
        doc = example.read_text(encoding="utf-8")
        descriptions = re.findall(r"^  主体：(.+)$", doc, re.M)
        self.assertGreaterEqual(len(descriptions), 6)
        self.assertEqual(len(set(descriptions)), 1)
        times = re.findall(r"^节拍 \d+ · (\d+)–(\d+) 秒", doc, re.M)
        cursor = 0
        for start, end in times:
            self.assertEqual(int(start), cursor)
            self.assertGreater(int(end), cursor)
            cursor = int(end)
        self.assertEqual(cursor, 15)

    def test_invalid_cases(self):
        case = {"id": "a", "input": "一句话"}
        for cases in ([], [case, case], [{"id": "x", "input": "  "}]):
            source = Mock(spec=Path)
            source.read_text.return_value = json.dumps(cases)
            with self.subTest(cases=cases), patch.object(runner, "CASES", source):
                with self.assertRaises(ValueError):
                    runner.load_inputs()

    def test_fenced_json_with_failure(self):
        fails = [{"n": 1, "why": "多余追问"}]
        raw = verdict(score=9, passes=list(range(2, len(runner.CHECKLIST) + 1)), fails=fails)
        self.assertEqual(runner.parse_verdict("```json\n" + raw + "\n```"), (9, fails))

    def test_bad_judgment_never_passes(self):
        for result in (verdict(score=11), verdict(score=-1), verdict(score=True),
                       verdict(passes=[]), verdict(fails=[{"n": 1, "why": "重复编号"}]),
                       verdict(fails=["错误"]), '{"passes":[1]}'):
            with self.subTest(result=result), self.assertRaises(ValueError):
                runner.parse_verdict(result)

    def test_judge_receives_original_input(self):
        create = Mock(side_effect=[response("脚本甲"), response("脚本乙"), response(verdict())])
        score, _, similarity = runner.evaluate(create, "模型", 0, "规则", "原始句子")
        self.assertEqual(score, 10)
        self.assertLess(similarity, 1)
        self.assertEqual(create.call_args_list[0], create.call_args_list[1])
        payload = json.loads(create.call_args.kwargs["messages"][1]["content"])
        self.assertEqual(payload, {"原始输入": "原始句子", "待评脚本": "脚本甲"})

    def test_empty_script_stops_before_judge(self):
        create = Mock(return_value=response("   "))
        with self.assertRaises(ValueError):
            runner.evaluate(create, "模型", 0, "规则", "输入")
        create.assert_called_once()

    @patch.dict(os.environ, {"OPENAI_API_KEY": "fake", "OPENAI_BASE_URL": "", "EVAL_MODEL": " "}, clear=True)
    def test_empty_settings_and_thresholds(self):
        sdk = Mock()
        create = sdk.OpenAI.return_value.chat.completions.create
        cases = [{"id": "试验", "input": "原句"}]
        with patch.dict(sys.modules, {"openai": sdk}), patch.object(
            runner, "load_inputs", return_value=("规则", cases)
        ), patch("builtins.print"):
            for score, second, expected in [(8, "甲", 0), (7, "甲", 1), (10, "乙", 1)]:
                create.side_effect = [response("甲"), response(second), response(verdict(score=score))]
                self.assertEqual(runner.main(), expected)
                self.assertEqual(create.call_args.kwargs["model"], "gpt-4o-mini")
                self.assertEqual(sdk.OpenAI.call_args.kwargs["base_url"], "https://api.openai.com/v1")

    def test_ci_and_dependency_policy(self):
        with patch.dict(sys.modules, {"openai": None}), patch.dict(os.environ, {}, clear=True), \
                patch("builtins.print"):
            self.assertEqual(runner.main(), 0)
            os.environ.update(OPENAI_API_KEY="fake", GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="push")
            self.assertEqual(runner.main(), 0)
            os.environ["GITHUB_EVENT_NAME"] = "workflow_dispatch"
            self.assertEqual(runner.main(), 1)


if __name__ == "__main__":
    unittest.main()
