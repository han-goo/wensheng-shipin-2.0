"""用本地合成的色块和音调验证媒体处理，不依赖模型或用户素材。"""

import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.media import boundary_frames, concat_videos, sample_frames, segment_lengths


def ffmpeg(*args):
    return subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-n", *args])


def rgb_channel(path):
    data = ffmpeg("-i", path, "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "-")
    return data.index(max(data[:3]))  # 首个像素中占主导的颜色通道


class DurationTests(unittest.TestCase):
    def test_segment_lengths(self):
        self.assertEqual(segment_lengths(), [10])
        for seconds in (0.5, 8, 10, 10.5, 15, 20, 30, 31.5):
            with self.subTest(seconds=seconds):
                full, rest = divmod(seconds, 10)
                expected = [10] * int(full) + ([rest] if rest else [])
                self.assertEqual(segment_lengths(seconds), expected)

    def test_invalid_duration(self):
        for seconds in (True, False, 0, -1, float("nan"), float("inf")):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                segment_lengths(seconds)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "需要 FFmpeg 和 ffprobe")
class MediaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "中文 路径'100%"
        self.root.mkdir()
        self.output = self.root / "片尾" / "成片.mp4"

    def clip(self, name="镜头", color="red", size="64x48", rate=10, audio=False, effect="", seconds=1):
        path = self.root / f"{name}.mp4"
        sound = ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", "-c:a", "aac"] if audio else []
        ffmpeg("-f", "lavfi", "-i", f"color=c={color}:s={size}:r={rate}:d={seconds}{effect}",
               *sound, "-c:v", "libx264", "-pix_fmt", "yuv420p", path)
        return path

    def test_thirty_seconds_in_order(self):
        sources = [self.clip(f"第{i}段", color, seconds=seconds)
                   for i, (color, seconds) in enumerate(zip(("red", "lime", "blue"), segment_lengths(30)), 1)]
        concat_videos(sources, self.output)
        frames = sample_frames(self.output, self.root / "整片检查", 30)
        self.assertEqual([rgb_channel(p) for p in frames], [0, 1, 2])
        duration = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                            "-show_entries", "stream=duration", "-of", "csv=p=0", self.output])
        self.assertAlmostEqual(float(duration), 30.0, delta=0.01)

    def test_partial_last_segment_ends_at_35_seconds(self):
        # 前三段各 10 秒。第四段在第 5 秒换色，裁剪后不得出现换色后的红帧。
        full = self.clip("前段", color="lime", seconds=10, audio=True)
        tail = self.clip("收尾", color="blue", seconds=10, audio=True,
                         effect=",drawbox=color=red:t=fill:enable='gte(t,5)'")
        windows = [(0, length) for length in segment_lengths(35)]
        concat_videos([full, full, full, tail], self.output, windows=windows)
        frames = sample_frames(self.output, self.root / "整片核对", 35)
        self.assertEqual([rgb_channel(p) for p in frames], [1, 1, 2])
        raw = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                       "stream=duration,codec_type", "-of", "json", self.output])
        streams = json.loads(raw)["streams"]
        self.assertEqual({s["codec_type"] for s in streams}, {"audio", "video"})
        for stream in streams:
            self.assertAlmostEqual(float(stream["duration"]), 35, delta=0.05)

    def test_boundary_order_and_no_overwrite(self):
        video = self.clip(effect=",drawbox=color=lime:t=fill:enable='between(n,1,8)'"
                                 ",drawbox=color=blue:t=fill:enable='eq(n,9)'")
        target = self.root / "接缝核对"
        frames = boundary_frames(video, target)
        self.assertGreaterEqual(len(frames), 6)
        self.assertEqual(len(set(frames)), len(frames))
        self.assertEqual([rgb_channel(p) for p in frames], [0] + [1] * (len(frames) - 2) + [2])
        frames[0].write_bytes(b"keep")
        with self.assertRaises((ValueError, FileExistsError)):
            boundary_frames(video, target)
        self.assertEqual(frames[0].read_bytes(), b"keep")

    def test_windows_trim_both_picture_and_sound(self):
        # 原片第 2–4 帧为绿色有声，第 5–8 帧为蓝色静音，其余红色。交换两段顺序。
        source = self.root / "有声素材.mp4"
        ffmpeg("-f", "lavfi", "-i", "color=red:s=64x48:r=10:d=1,"
               "drawbox=color=lime:t=fill:enable='between(n,2,4)',"
               "drawbox=color=blue:t=fill:enable='between(n,5,8)'",
               "-f", "lavfi", "-i", "sine=frequency=440:duration=1,volume=0:enable='gte(t,0.5)'",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", source)
        concat_videos([source, source], self.output, windows=[(0.5, 0.9), (0.2, 0.5)])
        data = ffmpeg("-i", self.output, "-vsync", "0", "-pix_fmt", "rgb24",
                      "-threads", "1", "-f", "rawvideo", "-")
        pixels = [data[i:i + 3] for i in range(0, len(data), 64 * 48 * 3)]
        self.assertEqual([p.index(max(p)) for p in pixels], [2] * 4 + [1] * 3)
        pcm = ffmpeg("-i", self.output, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-")
        samples = [abs(x) for x, in struct.iter_unpack("<h", pcm)]
        self.assertAlmostEqual(len(samples) / 8000, 0.7, delta=0.05)
        self.assertLess(max(samples[800:2400]), 100)
        self.assertGreater(max(samples[4000:4800]), 500)

    def test_invalid_windows_leave_no_output(self):
        video = self.clip()
        for windows in ([], [(0, 1), (0, 1)], [(-0.1, 1)], [(0.4, 0.4)], [(0.7, 0.2)],
                        [(0, 1.1)], [(float("nan"), 1)], [(0, float("inf"))]):
            with self.subTest(windows=windows):
                with self.assertRaises(ValueError):
                    concat_videos([video], self.output, windows=windows)
                self.assertFalse(self.output.exists())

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
