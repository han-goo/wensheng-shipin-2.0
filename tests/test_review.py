"""用模拟的多模态消息和判定记录验证视觉评审。不访问服务。"""

import json
import unittest

from scripts.review import build_messages, parse_review


PROFILE = {"id": "mei", "name": "小梅", "traits": "齐肩短发，黄色背包"}
VIEWS = {"front": "data:image/png;base64,YQ==", "side": "data:image/png;base64,Yg==",
         "back": "data:image/png;base64,Yw=="}
TRAITS = ("face", "hair", "clothes", "body", "accessories")


def report(*frames):
    check = "angle" if "front" in frames else "continuity"
    return {
        "frames": {f: dict.fromkeys(("identity", check, *TRAITS), "pass") for f in frames},
        "reason": "已检查发型和背包。",
    }


class ReviewTests(unittest.TestCase):
    def test_templates_match_parser_and_only_grade_targets(self):
        cases = (
            ("profile", (), ("front", "side", "back")),
            ("keyframe", ("previous_end", "keyframe"), ("keyframe",)),
            ("video", ("previous_end", "keyframe", "start", "middle", "end"), ("start", "middle", "end")),
        )
        for stage, extra, targets in cases:
            with self.subTest(stage=stage):
                images = {**VIEWS, **dict.fromkeys(extra, VIEWS["front"])}
                instructions, request = build_messages({**PROFILE, "path": "隐私路径"}, "原地转身", images)
                self.assertEqual(instructions["role"], "system")
                text = instructions["content"]
                schema = json.loads(text[text.index("{"):])
                self.assertEqual(tuple(schema["frames"]), targets)
                response = json.dumps(schema, ensure_ascii=False).replace("待判定", "pass")
                self.assertEqual(parse_review(response, stage)["verdict"], "pass")
                parts = request["content"]
                self.assertNotIn("隐私路径", parts[0]["text"])
                self.assertIn(PROFILE["traits"], parts[0]["text"])
                self.assertEqual([part["image_url"]["url"] for part in parts[2::2]], list(images.values()))
                for label, key in zip(parts[1::2], images, strict=True):
                    self.assertIn(key, label["text"])

    def test_reject_incomplete_or_remote_images(self):
        for images in (
            {"front": VIEWS["front"]},
            {**VIEWS, "previous_end": VIEWS["side"]},
            {**VIEWS, "middle": VIEWS["side"], "keyframe": VIEWS["side"]},
            {**VIEWS, "keyframe": "https://example.invalid/a.png"},
            {**VIEWS, "thumbnail": VIEWS["side"]},
        ):
            with self.subTest(images=images), self.assertRaises(ValueError):
                build_messages(PROFILE, "", images)

    def test_profile_checks_view_and_identity(self):
        result = report("front", "side", "back")
        result["frames"]["back"]["face"] = "hidden"
        self.assertEqual(parse_review(json.dumps(result), "profile")["verdict"], "pass")
        result["frames"]["side"]["face"] = "hidden"
        self.assertEqual(parse_review(json.dumps(result), "profile")["verdict"], "uncertain")
        for field in ("angle", "identity"):
            with self.subTest(field=field):
                result["frames"]["side"][field] = "fail"
                self.assertEqual(parse_review(json.dumps(result), "profile")["verdict"], "fail")
                result["frames"]["side"][field] = "pass"

    def test_visibility_and_inconclusive_keyframe(self):
        result = report("keyframe")
        checks = result["frames"]["keyframe"]
        checks["face"] = "hidden"
        self.assertEqual(parse_review(json.dumps(result), "keyframe")["verdict"], "pass")
        checks.update(dict.fromkeys(TRAITS, "hidden"))
        self.assertEqual(parse_review(json.dumps(result), "keyframe")["verdict"], "uncertain")

    def test_any_frame_can_block_the_video(self):
        result = report("start", "middle", "end")
        result["frames"]["end"]["accessories"] = "uncertain"
        self.assertEqual(parse_review(json.dumps(result), "video")["verdict"], "uncertain")
        for frame, field in (("start", "continuity"), ("middle", "clothes"), ("end", "identity")):
            with self.subTest(frame=frame):
                result["frames"][frame][field] = "fail"
                self.assertEqual(parse_review(json.dumps(result), "video")["verdict"], "fail")
                result["frames"][frame][field] = "pass"

    def test_malformed_results_cannot_pass(self):
        good = report("keyframe")
        checks = good["frames"]["keyframe"]
        for invalid in (
            None, "不是 JSON", "[]", json.dumps(report("start", "end")),
            json.dumps({**good, "reason": " "}), json.dumps({**good, "verdict": "pass"}),
            json.dumps(good).replace('"face":', '"face":"fail","face":'),
            json.dumps(good).replace('"body": "pass",', ""),
            *(json.dumps({**good, "frames": {"keyframe": {**checks, "identity": value}}})
              for value in ("hidden", "PASS", True, None, [])),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_review(invalid, "keyframe")
        with self.assertRaises(ValueError):
            parse_review(json.dumps(good), "video")
