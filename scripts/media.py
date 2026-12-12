"""本地 MP4 镜头检查、抽帧与顺序拼接。需要 FFmpeg 和 ffprobe。"""

import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def _run(tool, *args, cwd=None):
    try:
        result = subprocess.run(
            [tool, "-v", "error", *args], cwd=cwd, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=600,
        )
    except FileNotFoundError as exc:
        raise OSError(f"找不到 {tool}，请安装 FFmpeg 并加入 PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{tool} 处理超时，请检查镜头长度和编码") from exc
    if result.returncode or result.stderr:
        reason = result.stderr.decode("utf-8", "replace").strip()[:300]
        raise ValueError(f"{tool} 无法处理媒体，请检查 MP4 文件及编码。{reason}")
    return result.stdout


def _input(path):
    # 固定本地容器，避免把生成服务的响应解释成播放列表或远端地址。
    if not path.is_file():
        raise ValueError(f"找不到视频文件 {path.name}")
    return ["-protocol_whitelist", "file", "-f", "mov", "-i", str(path.resolve())]


def _publish(staged: Path, target: Path):
    """优先用硬链接原子发布，在 exFAT 等文件系统上改为独占创建。"""
    try:
        target.hardlink_to(staged)
        return
    except FileExistsError:
        raise
    except OSError:
        pass
    with staged.open("rb") as source:
        destination = target.open("xb")
        try:
            with destination:
                shutil.copyfileobj(source, destination)
        except BaseException:
            target.unlink(missing_ok=True)
            raise


def _probe(path, *, count=False):
    raw = _run("ffprobe", *(["-count_frames"] if count else []),
               "-show_entries", "stream=codec_type,width,height,avg_frame_rate,"
               "sample_aspect_ratio,duration,nb_read_frames,channels,sample_rate",
               "-of", "json", *_input(path))
    streams = json.loads(raw)["streams"]
    videos = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(videos) != 1 or len(audio) > 1:
        raise ValueError(f"{path.name} 需要一条视频轨，至多一条音轨")
    video = videos[0]
    seconds = float(video.get("duration", 0))
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f"无法确定 {path.name} 的视频时长")
    layout = tuple(video.get(k) for k in ("width", "height", "avg_frame_rate", "sample_aspect_ratio"))
    sound = (audio[0].get("channels"), audio[0].get("sample_rate")) if audio else None
    return seconds, layout, sound, int(video.get("nb_read_frames", 0))


def check_ratio(width, height, ratio):
    left, right = map(float, ratio.split(":"))
    if abs(width * right / (height * left) - 1) > 0.03:
        raise ValueError(f"素材尺寸 {width}×{height} 与项目画幅 {ratio} 不一致。")


def sample_frames(video: Path, output_dir: Path, expected_seconds: float,
                  ratio: str | None = None) -> list[Path]:
    """按解码帧序号提取首、中、尾帧，时长以视频轨为准。"""
    paths = [output_dir / name for name in ("first.png", "middle.png", "last.png")]
    if any(p.exists() or p.is_symlink() for p in paths):
        raise ValueError("目标抽帧文件已存在，请使用新目录")
    if not math.isfinite(expected_seconds) or expected_seconds <= 0:
        raise ValueError("预期时长必须是正数")
    duration, layout, _, frames = _probe(video, count=True)
    if ratio:
        check_ratio(*layout[:2], ratio)
    if abs(duration - expected_seconds) > 0.300001:
        raise ValueError(f"{video.name} 视频时长为 {duration:g} 秒，预期 {expected_seconds:g} 秒")
    if frames < 3:
        raise ValueError(f"{video.name} 不足三帧，无法完成抽检")

    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as tmp:
        select = "+".join(f"eq(n\\,{n})" for n in (0, frames // 2, frames - 1))
        _run("ffmpeg", "-n", "-xerror", *_input(video), "-map", "0:v:0",
             "-vf", f"select={select}", "-vsync", "0", "-threads", "1",
             "frame-%d.png", cwd=tmp)
        images = [Path(tmp) / f"frame-{i}.png" for i in (1, 2, 3)]
        if not all(p.is_file() and p.stat().st_size for p in images):
            raise ValueError("未能解码完整的首、中、尾帧")
        for path, image in zip(paths, images):
            _publish(image, path)
    return paths


def concat_videos(videos: list[Path], output: Path) -> Path:
    """按顺序合成 H.264 / AAC 文件。仅在转码和时长校验均成功后发布。"""
    if not videos or output.suffix.lower() != ".mp4":
        raise ValueError("请提供至少一个镜头，输出文件扩展名须为 .mp4")
    if output.exists() or output.is_symlink():
        raise ValueError(f"输出已存在，拒绝覆盖 {output.name}")
    clips = [_probe(path) for path in videos]
    if any(clip[1:3] != clips[0][1:3] for clip in clips):
        raise ValueError("镜头不兼容，请统一尺寸、像素宽高比、帧率、音轨数量、声道数和采样率")
    audio = clips[0][2] is not None
    inputs, filters, tracks = [], [], []
    for i, path in enumerate(videos):
        inputs.extend(_input(path))
        filters.append(f"[{i}:v:0]setpts=PTS-STARTPTS[v{i}]")
        tracks.append(f"[v{i}]")
        if audio:
            # AAC 末尾可能有填充采样，按每段画面时长对齐，防止接缝逐段漂移。
            filters.append(f"[{i}:a:0]asetpts=PTS-STARTPTS,apad,atrim=duration={clips[i][0]}[a{i}]")
            tracks.append(f"[a{i}]")
    filters.append("".join(tracks) + f"concat=n={len(videos)}:v=1:a={int(audio)}[v]"
                   + ("[a]" if audio else ""))
    sound = ["-map", "[a]", "-c:a", "aac"] if audio else []
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp).resolve() / "result.mp4"
        _run("ffmpeg", "-n", "-xerror", *inputs, "-filter_complex", ";".join(filters),
             "-map", "[v]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
             *sound, "-movflags", "+faststart", str(staged))
        seconds, _, track, _ = _probe(staged)
        if abs(seconds - sum(c[0] for c in clips)) > 0.300001 or bool(track) != audio:
            raise ValueError("成片时长或音轨校验失败")
        _publish(staged, output)
    return output
