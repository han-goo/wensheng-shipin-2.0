"""以合成色块代替人物，用模拟判定检查流程。测试不衡量真实视觉模型的准确率。"""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from scripts.characters import VIEWS
from scripts.pipeline import Manual, Pipeline
from scripts.storyboard import load_plan, plan, split_seconds
from scripts.studio import main, project_lock


def verdict(status="pass"):
    return {"verdict": status, "reason": "模型模拟判定"}


class Project(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root = self.tmp / "海边"
        self.views = {}
        for key, color in zip(VIEWS, ["blue", "red", "green"]):
            path = self.tmp / (key + ".png")
            Image.new("RGB", (96, 54), color).save(path)
            self.views[key] = path
        self.png = self.views["front"].read_bytes()
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))


class PlanTests(Project):
    def test_offline_plan_and_reuse(self):
        with patch("scripts.wan._request", side_effect=AssertionError("离线模式不得请求网络")):
            args = ["plan", str(self.root), "小岚在海边奔跑，11秒，竖屏", "--traits", "蓝衣白鞋"]
            for key, path in self.views.items():
                args += ["--" + key, str(path)]
            self.assertEqual(main(args), 0)
            info, _ = load_plan(self.root)
            self.assertEqual(info["ratio"], "9:16")
            self.assertEqual([s["seconds"] for s in info["shots"]], [5, 4, 2])
            for i, shot in enumerate(info["shots"]):
                prompt = shot["prompt"]
                self.assertEqual(prompt.count("【"), 7)
                self.assertEqual(prompt.count("蓝衣白鞋"), 3)
                self.assertIn("图1正面、图2侧面、图3背面", prompt)
                self.assertEqual("图4" in prompt, bool(i))
                self.assertIn(prompt, (self.root / "分镜.txt").read_text(encoding="utf-8"))
            new = plan(self.tmp / "另一部", "走入车站", reuse=self.root)
            self.assertEqual(new["character"], info["character"])
            self.assertEqual(main(args), 1)

    def test_production_notes_are_not_actions(self):
        info = plan(self.root, "我有正侧背三张设定图，小岚沿海岸奔跑，竖屏 11 秒。请帮我出分镜，我想手动出片。",
                    views=self.views)
        self.assertEqual(info["ratio"], "9:16")
        guide = (self.root / "关键帧.txt").read_text(encoding="utf-8")
        self.assertIn("9–11 秒", guide)
        for shot in info["shots"]:
            self.assertIn(shot["keyframe"], guide)
            self.assertNotRegex(shot["prompt"] + shot["keyframe"], "设定图|帮我|竖屏|出片")
            self.assertIn("海岸", shot["keyframe"])

    def test_seconds_and_action_count(self):
        for length in range(2, 601):
            shots = split_seconds(length)
            self.assertEqual(sum(shots), length)
            self.assertTrue(all(2 <= n <= 5 for n in shots))
        with self.assertRaises(ValueError):
            plan(self.root, "散步，15秒", views=self.views, actions=["向右走"])
        with self.assertRaises(ValueError):
            plan(self.root, "散步", views={"front": self.views["front"]})
        info = plan(self.root, "起身，然后走向窗户，最后远眺，15秒", views=self.views)
        for action, shot in zip(["起身", "走向窗户", "远眺"], info["shots"]):
            self.assertIn("，" + action + "\n", shot["prompt"])

    def test_explicit_opt_in_and_concurrent_lock(self):
        plan(self.root, "散步", views=self.views)
        with patch("scripts.studio.Wan") as client:
            for flags in ([], ["--e"], ["--execute", "--manual"], ["--execute", "--retries", "3"]):
                with self.assertRaises(SystemExit):
                    main(["run", str(self.root), *flags])
            with project_lock(self.root):
                self.assertEqual(main(["run", str(self.root), "--execute"]), 1)
            client.assert_not_called()

    def test_modified_plan_or_views_stop_execution(self):
        plan(self.root, "散步", views=self.views)
        session = Pipeline(self.root)
        session.save()
        file = self.root / "plan.json"
        file.write_bytes(file.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "分镜已改变"):
            Pipeline(self.root)
        session.refs["front"].write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "三视图"):
            session.run(Mock())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "需要 FFmpeg 和 ffprobe")
class WorkflowTests(Project):
    def setUp(self):
        super().setUp()
        self.backend = Mock(mode="wan")
        self.backend.review.return_value = verdict()
        self.backend.generate.return_value = self.png

    def clip(self, seconds=5, color="red"):
        path = self.tmp / (color + ".mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi",
                        "-i", f"color=c={color}:s=96x54:r=6:d={seconds}",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", path], check=True)
        return path.read_bytes()

    def run_project(self, retries=0):
        return Pipeline(self.root).run(self.backend, retries)

    def test_reject_only_second_clip_and_recheck_next_seam(self):
        plan(self.root, "海边奔跑，15 秒", views=self.views)
        clip = self.clip()
        self.backend.generate.side_effect = [self.png, clip, self.png, clip, clip, self.png, clip]
        self.backend.review.side_effect = [verdict()] * 4 + [verdict("fail")] + [verdict()] * 3
        first = self.run_project(retries=1)
        self.assertTrue(first.is_file())
        self.assertEqual([c.args[0] for c in self.backend.generate.call_args_list],
                         ["keyframe", "video", "keyframe", "video", "video", "keyframe", "video"])
        for call in self.backend.generate.call_args_list:
            stage, shot, ratio, refs, _, feedback = call.args
            self.assertEqual(tuple(refs)[:3], VIEWS)
            self.assertEqual("previous_end" in refs, shot["number"] > 1)
            self.assertEqual("keyframe" in refs, stage == "video")
            if feedback:
                self.assertEqual(shot["number"], 2)
        self.assertEqual(self.run_project(), first)  # 所有缓存均复用，不再发送请求
        self.assertEqual(main(["retake", str(self.root), "2", "--video-only"]), 0)
        self.backend.reset_mock()
        self.backend.generate.side_effect = [self.clip(color="blue")]
        self.backend.review.side_effect = [verdict()] * 3
        second = self.run_project()
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file())
        self.backend.generate.assert_called_once()
        self.assertEqual(self.backend.generate.call_args.args[1]["number"], 2)
        self.assertEqual([c.args[0] for c in self.backend.review.call_args_list],
                         ["video", "keyframe", "video"])

    def test_uncertain_halts_before_video_then_manual_confirmation(self):
        plan(self.root, "散步", views=self.views)
        self.backend.review.side_effect = [verdict(), verdict("uncertain")]
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "证据不足"):
                self.run_project(retries=2)
        self.backend.generate.assert_called_once()
        with patch("builtins.input", return_value="通过"), self.assertRaisesRegex(ValueError, "001.mp4"):
            Pipeline(self.root).run(Manual(self.root))
        state = json.loads((self.root / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["shots"]["1"]["keyframe"][0]["reviewer"], "manual")

    def test_persist_retry_limit_after_interrupted_review(self):
        plan(self.root, "散步", views=self.views)
        self.backend.review.side_effect = [verdict(), verdict("fail"), OSError("中断"), verdict("fail")]
        with self.assertRaises(OSError):
            self.run_project(1)
        with self.assertRaisesRegex(ValueError, "未通过"):
            self.run_project(1)
        self.assertEqual(self.backend.generate.call_count, 2)

    def test_unknown_submission_never_resubmits(self):
        plan(self.root, "散步", views=self.views)
        self.backend.generate.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.run_project()
        with self.assertRaisesRegex(ValueError, "提交结果未知"):
            self.run_project()
        self.backend.generate.assert_called_once()

    def test_manual_to_cloud_and_interrupted_poll(self):
        plan(self.root, "散步", views=self.views)
        (self.root / "inbox/001.png").write_bytes(self.png)
        with patch("builtins.input", return_value="通过"), self.assertRaisesRegex(ValueError, "001.mp4"):
            Pipeline(self.root).run(Manual(self.root))
        clip = self.clip()

        def poll(stage, shot, ratio, paths, folder, feedback):
            task = folder / "task.id"
            if task.exists():
                return clip
            task.write_text("001", encoding="ascii")
            raise TimeoutError()

        self.backend.generate.side_effect = poll
        with self.assertRaises(TimeoutError):
            self.run_project()
        self.assertTrue(self.run_project().is_file())

    def test_manual_local_export_and_tamper_detection(self):
        plan(self.root, "散步", views=self.views)
        (self.root / "inbox/001.png").write_bytes(self.png)
        (self.root / "inbox/001.mp4").write_bytes(self.clip())
        with patch("builtins.input", return_value="通过"), patch("scripts.wan._request") as request:
            self.assertEqual(main(["run", str(self.root), "--manual"]), 0)
            request.assert_not_called()
        self.assertEqual(len(list(self.root.glob("成片-*.mp4"))), 1)
        frame = next(self.root.rglob("last.png"))
        frame.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "抽帧文件"):
            self.run_project()
        self.backend.generate.assert_not_called()

    def test_wrong_orientation_stops_before_video(self):
        plan(self.root, "竖屏散步", views=self.views)
        with self.assertRaisesRegex(ValueError, "画幅"):
            self.run_project()
        self.backend.generate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
