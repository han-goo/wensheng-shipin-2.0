"""逐镜生成与验收。状态和素材都留在项目目录，按镜头、阶段、尝试次数分开保存。"""

import hashlib
import io
import json
from pathlib import Path
import shutil

from tempfile import mkdtemp

from PIL import Image, ImageOps

from .characters import VIEWS
from .media import check_ratio, concat_videos, sample_frames
from .storyboard import digest, load_plan, write_json


LABELS = {"profile": "三视图", "keyframe": "关键帧", "video": "视频"}
FILES = {"keyframe": "keyframe.png", "video": "video.mp4"}
SAMPLES = ("start", "middle", "end")


class Manual:
    mode = "manual"

    def __init__(self, root):
        self.root = root

    def generate(self, stage, shot, ratio, paths, directory, feedback):
        name = f"{shot['number']:03}{Path(FILES[stage]).suffix}"
        path = self.root / "inbox" / name
        if not path.is_file():
            raise ValueError(f"请在生成工具中按分镜和参考图制作{LABELS[stage]}，保存到 {path} 后继续 run。")
        if path.is_symlink() or not 0 < path.stat().st_size <= 128 * 1024**2:
            raise ValueError("请提供不超过 128 MiB 的本地有效文件。")
        return path.read_bytes()

    def review(self, stage, profile, prompt, paths):
        print(f"请打开下列文件，对照 {profile['name']} 的三视图和分镜逐项核对。")
        for key, path in paths.items():
            print(f"  {key}  {path}")
        print("核实正侧背顺序、单人、脸型、发型、服装、体型和配饰。背面只看可见特征。")
        if stage != "profile":
            print("请对照本镜分镜与关键帧，存在上一镜时一并检查接缝。")
        choice = input(f"{LABELS[stage]}验收，输入“通过”或“重做”，其他输入暂停 > ").strip()
        verdict = {"通过": "pass", "重做": "fail"}.get(choice, "uncertain")
        return {"verdict": verdict, "reason": {"pass": "人工通过", "fail": "人工退回",
                                               "uncertain": "等待人工确认"}[verdict]}


def _hash(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"项目素材缺失或路径异常，{path}")
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _keyframe(data, ratio):
    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG")) as image:
            if max(image.size) > 4096 or getattr(image, "is_animated", False):
                raise ValueError("关键帧应为长边不超过 4096 像素的单幅图。")
            frame = ImageOps.exif_transpose(image).convert("RGB")
            check_ratio(frame.width, frame.height, ratio)
            frame.info.clear()
            buf = io.BytesIO()
            frame.save(buf, "PNG")
            return buf.getvalue()
    except (Image.DecompressionBombError, OSError, SyntaxError):
        raise ValueError("关键帧无法解码。请使用有效图片。") from None


def _decision(record):
    return record.get("review", {}).get("verdict")


class Pipeline:
    def __init__(self, root):
        self.root = root
        self.plan, plan_hash = load_plan(root)
        self.profile = self.plan["character"]
        self.refs = {k: root / self.profile["views"][k]["path"] for k in VIEWS}
        self.path = root / "state.json"
        self.state = {"plan_sha256": plan_hash, "profile": {}, "shots": {}, "exports": {}}
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))
            if self.state["plan_sha256"] != plan_hash:
                raise ValueError("分镜已改变，不能沿用旧验收记录。请还原计划或新建项目。")

    def verify_profile(self):
        for key, path in self.refs.items():
            if _hash(path) != self.profile["views"][key]["sha256"]:
                raise ValueError("三视图在制作期间发生变化。请还原档案。")

    def save(self):
        write_json(self.path, self.state)

    def retake(self, number, video_only=False):
        shots = self.state["shots"]
        if str(number) not in shots:
            raise ValueError("该镜头还没有生成记录。")
        current = shots[str(number)]
        if video_only and _decision(current["keyframe"][-1]) != "pass":
            raise ValueError("请先通过关键帧检查。")
        for stage in (("video",) if video_only else ("keyframe", "video")):
            if current[stage]:
                current[stage][-1]["retired"] = True
        self.save()

    def _review(self, record, stage, prompt, paths):
        evidence = {key: _hash(path) for key, path in paths.items()}
        if record.get("evidence") == evidence:
            decision = _decision(record)
            manual_check = self.backend.mode == "manual" and (
                decision == "uncertain" or (stage == "profile" and decision == "fail"))
            if decision and not manual_check:
                return decision
        if "review" in record:
            record.setdefault("history", []).append({key: record[key] for key in ("review", "evidence", "reviewer")})
        self.verify_profile()
        review = self.backend.review(stage, self.profile, prompt, paths)
        record.update(review=review, evidence=evidence, reviewer=self.backend.mode)
        self.save()
        print(f"{LABELS[stage]} · {review['reason']}")
        return review["verdict"]

    def _stage(self, shot, stage, refs, retries):
        number = shot["number"]
        records = self.state["shots"].setdefault(str(number), {"keyframe": [], "video": []})[stage]
        retry = 0
        while True:
            if not records or records[-1].get("retired"):
                records.append({"source": self.backend.mode, "retry": retry})
                self.save()
            record = records[-1]
            folder = self.root / "shots" / f"{number:03}" / f"{stage}-{len(records)}"
            if folder.resolve() != folder.absolute():
                raise ValueError("镜头目录不能使用链接。")
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / FILES[stage]
            if "sha256" not in record:
                if record.get("submitted") and not (folder / "task.id").is_file():
                    raise ValueError(f"第 {number} 镜提交结果未知。请先核实用量，再用 retake 重做。")
                if record.get("submitted") and self.backend.mode != "wan":
                    raise ValueError("本镜已有待查询的云端任务，请用 --execute 恢复或 retake 重做。")
                self.verify_profile()
                if self.backend.mode == "wan":
                    record.update(source="wan", submitted=True)
                    self.save()
                feedback = records[-2].get("review", {}) if len(records) > 1 else {}
                reason = feedback.get("reason", "") if feedback.get("verdict") == "fail" else ""
                data = self.backend.generate(stage, shot, self.plan["ratio"], refs, folder, reason)
                if stage == "keyframe":
                    data = _keyframe(data, self.plan["ratio"])
                with path.open("xb") as file:
                    file.write(data)
                record.update(sha256=digest(data), source=self.backend.mode)
                self.save()
            if _hash(path) != record["sha256"]:
                raise ValueError(f"第 {number} 镜素材被替换，请还原文件或使用 retake。")
            if stage == "keyframe":
                images = {"keyframe": path}
            else:
                if "frames" not in record:
                    target = folder / "frames"
                    if target.exists():
                        target = Path(mkdtemp(prefix="frames-", dir=folder))
                    try:
                        frames = sample_frames(path, target, shot["seconds"], self.plan["ratio"])
                    except (ValueError, OSError) as exc:
                        raise ValueError(f"{exc} 更换视频时请先执行 retake 项目目录 {number} --video-only。") from exc
                    record["frame_dir"] = target.name
                    record["frames"] = {k: {"name": f.name, "sha256": _hash(f)}
                                        for k, f in zip(SAMPLES, frames, strict=True)}
                    self.save()
                images = {}
                target = folder / record["frame_dir"]
                if target.resolve().parent != folder.resolve():
                    raise ValueError("抽帧目录异常。")
                for k in SAMPLES:
                    item = record["frames"][k]
                    frame = target / item["name"]
                    if frame.resolve().parent != target.resolve() or _hash(frame) != item["sha256"]:
                        raise ValueError("抽帧文件与审核记录不一致。")
                    images[k] = frame
            previous = _decision(record)
            prompt = shot["keyframe"] if stage == "keyframe" else shot["prompt"]
            decision = self._review(record, stage, prompt, {**refs, **images})
            if decision == "pass":
                return path, images.get("end")
            if decision != "fail":
                raise ValueError(f"第 {number} 镜{LABELS[stage]}证据不足，请用 --manual 复核。")
            # 上一镜重做只触发接缝复查，不连锁重生成已经通过的镜头。
            retry = record.get("retry", 0) + 1
            if previous or retry > retries:
                flag = " --video-only" if stage == "video" else ""
                raise ValueError(f"第 {number} 镜{LABELS[stage]}未通过。请执行 retake 项目目录 {number}{flag}。")
            record["retired"] = True
            self.save()

    def run(self, backend, retries=0):
        self.verify_profile()
        if not shutil.which("ffprobe") or not shutil.which("ffmpeg"):
            raise ValueError("请先安装 FFmpeg 和 ffprobe。")
        if retries not in (0, 1, 2) or (retries and backend.mode == "manual"):
            raise ValueError("自动重试仅适用于 --execute，每阶段最多额外尝试两次。")
        self.backend = backend
        if self._review(self.state["profile"], "profile", "", self.refs) != "pass":
            raise ValueError("三视图未通过，请修正原图后新建项目。存疑时用 --manual 复核。")
        previous, clips = None, []
        for shot in self.plan["shots"]:
            print(f"第 {shot['number']} 镜 · {shot['seconds']} 秒")
            refs = dict(self.refs)
            if previous:
                refs["previous_end"] = previous
            keyframe, _ = self._stage(shot, "keyframe", refs, retries)
            video, previous = self._stage(shot, "video", {**refs, "keyframe": keyframe}, retries)
            clips.append(video)
        batch = digest("".join(_hash(c) for c in clips).encode())[:16]
        output = self.root / f"成片-{batch}.mp4"
        if output.exists():
            if self.state["exports"].get(batch) != _hash(output):
                raise ValueError("同名成片已存在且校验不符，请先另存。")
        else:
            concat_videos(clips, output)
            self.state["exports"][batch] = _hash(output)
            self.save()
        return output
