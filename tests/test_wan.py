"""用临时色块和模拟响应检查百炼请求，不访问网络。"""

import base64
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch

from PIL import Image

from scripts import wan


BASE = "https://ws-test.cn-beijing.maas.aliyuncs.com"
RESULT = "https://example.oss-cn-beijing.aliyuncs.com/result?token=fake"
SHOT = {"prompt": "转身走向树下", "seconds": 4}


def response(**fields):
    return json.dumps({"output": fields}).encode()


class WanTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, DASHSCOPE_WORKSPACE_ID="ws-test",
                                     DASHSCOPE_API_KEY="fake-key"))
        self.request = self.enterContext(patch.object(wan, "_request", autospec=True))
        self.sleep = self.enterContext(patch.object(wan.time, "sleep"))
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.client = wan.Wan()
        self.paths, self.urls = {}, {}
        # 故意打乱输入顺序，验证三视图与上镜尾帧的实际内容及顺序。
        for i, key in enumerate(("side", "back", "front", "previous_end", "keyframe")):
            path = self.root / f"{key}.png"
            Image.new("RGB", (240, 240), (i * 40, 50, 80)).save(path)
            self.paths[key] = path
            self.urls[key] = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()
        self.refs = [self.urls[k] for k in ("front", "side", "back", "previous_end")]

    def test_keyframe_uses_original_views_and_optional_previous_end(self):
        for first in (True, False):
            with self.subTest(first=first):
                paths = self.paths.copy()
                del paths["keyframe"]
                if first:
                    del paths["previous_end"]
                reply = response(choices=[{"message": {"content": [{"image": RESULT}]}}])
                self.request.side_effect = [reply, b"png"]
                image = self.client.generate("keyframe", SHOT, "9:16", paths, self.root, "背包应为蓝色")
                self.assertEqual(image, b"png")
                create, download = self.request.call_args_list[-2:]
                url, body, headers = create.args
                self.assertEqual(url, BASE + "/api/v1/services/aigc/multimodal-generation/generation")
                self.assertEqual(headers["Authorization"], "Bearer fake-key")
                self.assertEqual(body["model"], "wan2.7-image")
                self.assertEqual(body["parameters"]["size"], "720*1280")
                parts = body["input"]["messages"][0]["content"]
                self.assertEqual([p["image"] for p in parts[:-1]], self.refs[:3] if first else self.refs)
                self.assertIn("背包应为蓝色", parts[-1]["text"])
                self.assertEqual(download, call(RESULT, limit=20 * wan.MIB))

    def test_video_binds_first_frame_and_resumes_without_resubmitting(self):
        self.request.side_effect = [
            response(task_id="task-123"), response(task_status="PENDING"),
            response(task_status="RUNNING"), ValueError("模拟中断"),
            response(task_status="SUCCEEDED", video_url=RESULT), b"mp4",
        ]
        args = ("video", SHOT, "9:16", self.paths, self.root, "")
        with self.assertRaisesRegex(ValueError, "模拟中断"):
            self.client.generate(*args)
        self.assertEqual((self.root / "task.id").read_text(), "task-123")
        self.assertEqual(wan.Wan().generate(*args), b"mp4")
        create, *polls, download = self.request.call_args_list
        url, body, headers = create.args
        self.assertEqual(url, BASE + "/api/v1/services/aigc/video-generation/video-synthesis")
        self.assertEqual(headers["X-DashScope-Async"], "enable")
        self.assertEqual(body["model"], "wan2.7-r2v")
        self.assertEqual(body["parameters"]["duration"], SHOT["seconds"])
        media = [{"type": "reference_image", "url": ref} for ref in self.refs]
        media.append({"type": "first_frame", "url": self.urls["keyframe"]})
        self.assertEqual(body["input"]["media"], media)
        self.assertEqual([p.args[:2] for p in polls], [(BASE + "/api/v1/tasks/task-123", None)] * 4)
        self.assertEqual(self.sleep.call_count, 2)
        self.assertEqual(download, call(RESULT, limit=128 * wan.MIB))

    def test_vision_review_checks_all_images_and_honors_failure(self):
        profile = {"id": "a", "name": "小安", "traits": "蓝色背包", "path": "私有路径"}
        fields = "identity continuity face hair clothes body accessories".split()
        frames = {name: dict.fromkeys(fields, "pass") for name in ("start", "middle", "end")}
        frames["middle"]["clothes"] = "fail"
        report = json.dumps({"frames": frames, "reason": "中间帧衣服变色"})
        self.request.return_value = json.dumps({"choices": [{"message": {"content": report}}]}).encode()
        paths = dict(self.paths, start=self.paths["front"], middle=self.paths["side"], end=self.paths["back"])
        result = self.client.review("video", profile, SHOT["prompt"], paths)
        self.assertEqual(result["verdict"], "fail")
        url, body, _ = self.request.call_args.args
        self.assertEqual(url, BASE + "/compatible-mode/v1/chat/completions")
        self.assertEqual(body["model"], "qwen3-vl-plus")
        self.assertNotIn("私有路径", str(body))
        parts = body["messages"][1]["content"]
        images = [item["image_url"]["url"] for item in parts if item["type"] == "image_url"]
        self.assertEqual(images, list(self.urls.values()) + self.refs[:3])

    def test_reject_untrusted_downloads_before_request(self):
        for url in ("http://bucket.aliyuncs.com/a", "https://bucket.aliyuncs.com.example.org/a",
                    "https://example.org@bucket.aliyuncs.com/a", "https://bucket.aliyuncs.com:81/a"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                wan._download(url, 100)
        self.request.assert_not_called()

    def test_invalid_workspace_task_or_image_cannot_trigger_request(self):
        with patch.dict(os.environ, DASHSCOPE_WORKSPACE_ID="other.example.org/path"), self.assertRaises(ValueError):
            wan.Wan()
        (self.root / "task.id").write_text("../other", encoding="ascii")
        with self.assertRaises(ValueError):
            self.client.generate("video", SHOT, "9:16", self.paths, self.root, "")
        Image.new("RGB", (60, 60)).save(self.paths["front"])
        with self.assertRaises(ValueError):
            self.client.generate("keyframe", SHOT, "9:16", self.paths, self.root, "")
        self.request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
