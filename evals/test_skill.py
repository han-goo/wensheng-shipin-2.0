"""检查可见的节拍、动作与交接。用例中的预期用于审阅示例，不模拟 Muse 生成。"""

import json
from pathlib import Path
import re
import unittest

from scripts.media import segment_lengths

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "evals/cases.json").read_text(encoding="utf-8"))
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")
BEAT = re.compile(r"^(\d+(?:\.\d+)?)–(\d+(?:\.\d+)?) 秒\s+(.+)$")


def lengths(case):
    return segment_lengths() if case["seconds"] is None else segment_lengths(case["seconds"])


def check_block(block, seconds, events):
    cursor = 0
    actions = []
    for line in block.splitlines():
        match = BEAT.fullmatch(line)
        if not match:
            continue
        start, end = map(float, match.groups()[:2])
        if start != cursor or end <= start or end > seconds:
            raise ValueError(f"节拍不连续或越界，{line}")
        cursor = end
        actions.append(match[3])
    if len(actions) < 2 or cursor != seconds:
        raise ValueError(f"节拍未覆盖预期的 {seconds} 秒")
    remaining = "\n".join(actions)
    for event in events:
        _, found, remaining = remaining.partition(event)
        if not found:
            raise ValueError(f"动作遗漏或顺序错误，{event}")


class MuseExamples(unittest.TestCase):
    def test_examples_have_local_timing_and_actions(self):
        for case in CASES:
            with self.subTest(topic=case["topic"]):
                if "file" not in case:
                    self.assertEqual(lengths(case), case["segments"])
                    self.assertTrue(case["input"] and case["check"])
                    continue
                doc = (ROOT / case["file"]).read_text(encoding="utf-8")
                blocks = re.findall(r"```text\n(.+?)\n```", doc, re.S)
                for block, seconds, events in zip(blocks, lengths(case), case["events"], strict=True):
                    check_block(block, seconds, events)

    def test_all_examples_covered(self):
        self.assertEqual({p.name for p in (ROOT / "examples").glob("*.md")},
                         {Path(c["file"]).name for c in CASES if c.get("file", "").startswith("examples/")})

    def test_reject_missing_actions_and_timing_errors(self):
        for bad in ("0–4 秒 手握窗扣\n5–8 秒 推开窗", "0–6 秒 手握窗扣\n5–8 秒 推开窗",
                    "0–4 秒 手握窗扣\n4–7 秒 推开窗", "0–4 秒 回头\n4–8 秒 微笑",
                    "0–4 秒 推开窗\n4–8 秒 手握窗扣"):
            with self.subTest(example=bad), self.assertRaises(ValueError):
                check_block(bad, 8, ["握窗扣", "推开窗"])

    def test_links_and_discoverability(self):
        for doc in ROOT.rglob("*.md"):
            for link in re.findall(r"\]\(([^)\s]+)\)", doc.read_text(encoding="utf-8")):
                if link.startswith(("https://", "#")):
                    continue
                path = (doc.parent / link.split("#")[0]).resolve()
                self.assertTrue(path.is_relative_to(ROOT) and path.is_file(), (doc.name, link))
        for doc in (ROOT / "references").glob("*.md"):
            self.assertIn(f"(./references/{doc.name})", SKILL)

    def test_paste_prompt_and_skill_agree(self):
        prompt = (ROOT / "muse.txt").read_text(encoding="utf-8")
        self.assertIn("(./muse.txt)", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn(f"默认 {segment_lengths()[0]} 秒", prompt)
        for text in (prompt, SKILL):
            with self.subTest(title=text.splitlines()[0]):
                self.assertIn("直接用原文件起拍", text)
                self.assertIn("跳过重绘", text)
                self.assertIn("第一处运动", text)
                self.assertIn("未核验", text)

    def test_defaults_agree_with_skill(self):
        default = re.search(r"未指定总时长时生成 (\d+) 秒", SKILL)
        self.assertIsNotNone(default)
        self.assertEqual([int(default[1])], segment_lengths())
        plans = re.findall(r"(\d+) 秒(?:为|按) ([\d＋]+) 秒", SKILL)
        self.assertIn(("30", "10＋10＋10"), plans)
        for target, expression in plans:
            self.assertEqual(segment_lengths(int(target)), [int(x) for x in expression.split("＋")])


if __name__ == "__main__":
    unittest.main()
