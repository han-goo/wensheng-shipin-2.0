"""用本地合成的色块和音调验证媒体处理，不依赖模型或用户素材。"""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.media import concat_videos, sample_frames


def ffmpeg(*args):
    return subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-n", *args])


def rgb_channel(path):
    data = ffmpeg("-i", path, "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "-")
    return data.index(max(data[:3]))  # 首个像素中占主导的颜色通道


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "需要 FFmpeg 和 ffprobe")
class MediaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "中文 路径'100%"
        self.root.mkdir()
        self.output = self.root / "片尾" / "成片.mp4"

    def clip(self, name="镜头", color="red", size="64x48", rate=10, audio=False, effect=""):
        path = self.root / f"{name}.mp4"
        sound = ["-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac"] if audio else []
        ffmpeg("-f", "lavfi", "-i", f"color=c={color}:s={size}:r={rate}:d=1{effect}",
               *sound, "-c:v", "libx264", "-pix_fmt", "yuv420p", path)
        return path

    def test_exact_frame_indices(self):
        # 十帧中只有第 5 和第 9 帧换色（从零起算）。
        video = self.clip(effect=",drawbox=color=lime:t=fill:enable='eq(n,5)'"
                                 ",drawbox=color=blue:t=fill:enable='eq(n,9)'")
        frames = sample_frames(video, self.root / "检查", 1.2)
        self.assertEqual([rgb_channel(p) for p in frames], [0, 1, 2])
        with self.assertRaisesRegex(ValueError, "已存在"):
            sample_frames(video, self.root / "检查", 1)

    def test_reject_mismatch_and_missing_frames(self):
        video = self.clip()
        for seconds in (1.4, float("nan"), -1):
            with self.subTest(seconds=seconds), self.assertRaisesRegex(ValueError, "时长"):
                sample_frames(video, self.root, seconds)
        with self.assertRaisesRegex(ValueError, "不足三帧"):
            sample_frames(self.clip("低帧率", rate=2), self.root, 1)
        self.assertFalse(list(self.root.glob("*.png")))

    def test_reject_invalid_input(self):
        broken = self.root / "损坏.mp4"
        broken.write_bytes(b"not a video")
        with self.assertRaises(ValueError):
            sample_frames(broken, self.root, 1)
        with self.assertRaises(ValueError):
            concat_videos([broken], self.output)
        self.assertFalse(self.output.exists())

    def test_concat_order_and_no_overwrite(self):
        first, last = self.clip("乙", "blue"), self.clip("甲")
        self.assertEqual(concat_videos([first, last], self.output), self.output)
        frames = sample_frames(self.output, self.root, 2)
        self.assertEqual([rgb_channel(p) for p in frames], [2, 0, 0])
        before = self.output.read_bytes()
        with self.assertRaisesRegex(ValueError, "覆盖"):
            concat_videos([first], self.output)
        self.assertEqual(self.output.read_bytes(), before)

    def test_preserve_sound(self):
        video = self.clip(audio=True)
        concat_videos([video, video, video], self.output)
        data = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
            "-of", "json", self.output,
        ])
        streams = json.loads(data)["streams"]
        self.assertEqual([s["codec_type"] for s in streams], ["video", "audio"])
        for stream in streams:
            self.assertAlmostEqual(float(stream["duration"]), 3, delta=0.05)

    def test_no_hardlinks(self):
        video = self.clip()
        with patch.object(Path, "hardlink_to", side_effect=OSError("不支持硬链接")):
            with patch("scripts.media.shutil.copyfileobj", side_effect=OSError("磁盘已满")):
                with self.assertRaisesRegex(OSError, "磁盘已满"):
                    concat_videos([video], self.output)
            self.assertFalse(self.output.exists())
            concat_videos([video], self.output)
            frames = sample_frames(self.output, self.root, 1)
            self.assertEqual([rgb_channel(p) for p in frames], [0, 0, 0])

    def test_no_overwrite_during_export(self):
        video = self.clip()

        def concurrent_write(*_):
            self.output.write_bytes(b"other")
            raise OSError("不支持硬链接")

        with patch.object(Path, "hardlink_to", side_effect=concurrent_write):
            with self.assertRaises(FileExistsError):
                concat_videos([video], self.output)
        self.assertEqual(self.output.read_bytes(), b"other")

    def test_reject_incompatible_clips(self):
        video = self.clip()
        for i, settings in enumerate(({"size": "48x64"}, {"rate": 12}, {"audio": True})):
            with self.subTest(**settings), self.assertRaisesRegex(ValueError, "不兼容"):
                concat_videos([video, self.clip(str(i), **settings)], self.output)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
