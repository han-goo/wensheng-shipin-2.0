"""本地角色库。校验三张参考图的文件与像素，人物身份及角度仍需看图确认。"""

import hashlib
import io
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps


VIEWS = ("front", "side", "back")
MAX_BYTES = 20 * 1024 * 1024
MAX_EDGE = 4096


def _local(path: Path) -> Path:
    if path.is_symlink() or path.resolve() != path:
        raise ValueError(f"角色库不允许使用链接或跳转目录：{path.name}")
    return path


def _folder(root: Path, character_id: str) -> Path:
    if (not isinstance(character_id, str)
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", character_id)
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM\d|LPT\d", character_id, re.I)):
        raise ValueError("角色编号须以字母或数字开头，仅含英文、数字、-、_，最多 64 位且避开设备名")
    return _local(_local(root.resolve() / "characters") / character_id)


def _validate(profile: dict, character_id: str) -> None:
    if (not isinstance(profile, dict) or profile.get("id") != character_id
            or not isinstance(profile.get("name"), str) or not profile["name"].strip()
            or not isinstance(profile.get("traits"), str)):
        raise ValueError("请检查角色编号、名称与特征描述，名称不能为空")
    if not isinstance(profile.get("views"), dict) or set(profile["views"]) != set(VIEWS):
        raise ValueError("请分别提供正面 front、侧面 side、背面 back 三张参考图")


def _read(path: Path) -> bytes:
    if not path.is_file():
        raise ValueError(f"找不到参考图：{path.name}")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"参考图不能超过 20 MiB：{path.name}")
    return path.read_bytes()


def _decode(data: bytes, view: str) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as src:
            if max(src.size) > MAX_EDGE or getattr(src, "is_animated", False):
                raise ValueError(f"{view} 须为单帧图片，长边最多 {MAX_EDGE} 像素")
            rgba = ImageOps.exif_transpose(src).convert("RGBA")
            clean = Image.new("RGB", rgba.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            return clean
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"{view} 无法解码，请使用有效的 PNG、JPEG 或 WebP 图片") from exc


def _record(character_id: str, view: str, data: bytes) -> dict:
    return {"path": f"characters/{character_id}/{view}.png", "sha256": hashlib.sha256(data).hexdigest()}


def _check_distinct(views: dict) -> None:
    if len({item["sha256"] for item in views.values()}) != len(VIEWS):
        raise ValueError("参考图内容重复，请分别提供不同角度的正面、侧面和背面图")


def register(root: Path, character_id: str, name: str, views: dict[str, Path], traits: str = "") -> dict:
    """先在临时目录完成校验及归档，再一次性发布档案，保留原图和既有角色。"""
    folder = _folder(root, character_id)
    profile = {"id": character_id, "name": name, "traits": traits, "views": views}
    _validate(profile, character_id)
    if folder.exists():
        raise ValueError(f"角色编号 {character_id} 已存在，请使用新的编号")
    # 校验失败时新项目仍须为空，允许用户修正图片后在原位置重新规划。
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / character_id
        stage.mkdir()
        records = {}
        for view in VIEWS:
            if not isinstance(views[view], (str, Path)):
                raise ValueError(f"请提供 {view} 参考图的文件路径")
            image = _decode(_read(Path(views[view])), view)
            path = stage / f"{view}.png"
            image.save(path)
            records[view] = _record(character_id, view, _read(path))
        _check_distinct(records)
        profile["views"] = records
        content = json.dumps(profile, ensure_ascii=False, indent=2) + "\n"
        (stage / "profile.json").write_text(content, encoding="utf-8")
        folder.parent.mkdir(exist_ok=True)
        stage.rename(folder)
    return profile


def load_profile(root: Path, character_id: str) -> dict:
    """只读取约定位置的文件，逐一核对角色、路径、内容摘要和图片可读性。"""
    folder = _folder(root, character_id)
    try:
        profile = json.loads(_local(folder / "profile.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"无法读取角色 {character_id} 的档案，请检查 profile.json") from exc
    _validate(profile, character_id)
    for view in VIEWS:
        data = _read(_local(folder / f"{view}.png"))
        if profile["views"][view] != _record(character_id, view, data):
            raise ValueError(f"{view} 参考图的路径或内容已更改，请核对角色档案")
        _decode(data, view)
    _check_distinct(profile["views"])
    return profile
