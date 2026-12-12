"""角色库离线测试，只在临时目录中创建合成图。"""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from scripts.characters import load_profile, register


class CharacterTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / "演示 项目"
        self.folder = self.root / "characters" / "A-1"
        self.views = {}
        for view, color in (("front", "green"), ("side", "red"), ("back", "blue")):
            self.views[view] = self.base / f"来自原稿_{view}.png"
            Image.new("RGB", (48, 32), color).save(self.views[view])

    def register(self):
        return register(self.root, "A-1", "阿南", self.views, "蓝衣，短发")

    def test_round_trip_orientation_privacy_and_portability(self):
        exif = Image.Exif()
        exif[274] = 6
        exif[270] = "不应保留的文字"
        self.views["front"] = self.base / "角色.jpg"
        Image.new("RGB", (48, 32), "green").save(self.views["front"], exif=exif)
        Image.new("RGBA", (48, 32), (100, 0, 0, 0)).save(self.views["side"])
        source = self.views["front"].read_bytes()
        profile = self.register()
        self.assertEqual(self.views["front"].read_bytes(), source)
        self.assertEqual(profile["views"]["front"]["path"], "characters/A-1/front.png")
        self.assertEqual(profile["traits"], "蓝衣，短发")
        with Image.open(self.folder / "front.png") as front, Image.open(self.folder / "side.png") as side:
            self.assertEqual(front.size, (32, 48))
            self.assertFalse(front.getexif())
            self.assertEqual(side.getpixel((0, 0)), (255, 255, 255))
        moved = self.root.rename(self.base / "另一个目录")
        self.assertEqual(load_profile(moved, "A-1"), profile)

    def test_invalid_id_and_missing_fields(self):
        for bad in ("..", "../escape", r"..\escape", "C:disk", "con", "LPT1", "a" * 65, ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                register(self.root, bad, "阿南", self.views)
        with self.assertRaises(ValueError):
            register(self.root, "A-1", " ", self.views)
        del self.views["back"]
        with self.assertRaises(ValueError):
            self.register()
        self.assertFalse(self.folder.exists())

    def test_damaged_large_or_duplicate_image_leaves_no_profile(self):
        back = self.views["back"]
        back.write_bytes(b"not an image")
        with self.assertRaisesRegex(ValueError, "解码"):
            self.register()
        Image.new("RGB", (4097, 1)).save(back)
        with self.assertRaisesRegex(ValueError, "长边"):
            self.register()
        Image.new("RGBA", (48, 32), "red").save(back, compress_level=0)
        self.assertNotEqual(back.read_bytes(), self.views["side"].read_bytes())
        with self.assertRaisesRegex(ValueError, "重复"):
            self.register()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_reject_multiframe_and_overlarge_files(self):
        path = self.views["side"]
        frame = Image.new("RGB", (48, 32), "red")
        frame.save(path, save_all=True, append_images=[Image.new("RGB", (48, 32), "white")])
        with self.assertRaisesRegex(ValueError, "单帧"):
            self.register()
        with path.open("wb") as stream:
            stream.truncate(20 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ValueError, "20 MiB"):
            self.register()

    def test_no_overwrite(self):
        before = self.register()
        with self.assertRaisesRegex(ValueError, "已存在"):
            register(self.root, "A-1", "新角色", self.views)
        self.assertEqual(load_profile(self.root, "A-1"), before)

    def test_reject_replaced_or_deleted_reference(self):
        self.register()
        front = self.folder / "front.png"
        front.write_bytes(self.views["back"].read_bytes())
        with self.assertRaisesRegex(ValueError, "已更改"):
            load_profile(self.root, "A-1")
        front.unlink()
        with self.assertRaisesRegex(ValueError, "找不到"):
            load_profile(self.root, "A-1")

    def test_reject_foreign_paths_and_invalid_profiles(self):
        profile = self.register()
        profile["views"]["front"]["path"] = "../outside.png"
        for data in (profile, [], {"id": "A-1", "name": "阿南"}):
            (self.folder / "profile.json").write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(data=data), self.assertRaises(ValueError):
                load_profile(self.root, "A-1")

    def test_reject_linked_character_library(self):
        self.root.mkdir()
        outside = self.base / "外部目录"
        outside.mkdir()
        link = self.root / "characters"
        if os.name == "nt":
            # Windows 下普通用户也能创建目录联接。
            from _winapi import CreateJunction
            CreateJunction(str(outside), str(link))
        else:
            link.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "链接"):
            self.register()
        self.assertFalse((outside / "A-1").exists())


if __name__ == "__main__":
    unittest.main()
