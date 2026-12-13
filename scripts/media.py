"""仅供具备文件与本地媒体处理能力的执行环境使用。核心 Muse 指令独立可用。"""

from fractions import Fraction
import json
import math
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def segment_lengths(seconds=10) -> list[float]:
    """将目标时长分成整十秒和尾段。动作发生时间由 Muse 按剧情安排。"""
    if (type(seconds) not in (int, float) or not math.isfinite(seconds)
            or seconds <= 0):
        raise ValueError("需要正数秒数")
    count, tail = divmod(seconds, 10)
    return [10] * int(count) + ([tail] if tail else [])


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


def sample_frames(video: Path, output_dir: Path, expected_seconds: float) -> list[Path]:
    """按解码帧序号提取首、中、尾帧，时长以视频轨为准。"""
    paths = [output_dir / name for name in ("first.png", "middle.png", "last.png")]
    if not math.isfinite(expected_seconds) or expected_seconds <= 0:
        raise ValueError("预期时长必须是正数")
    duration, _, _, frames = _probe(video, count=True)
    if abs(duration - expected_seconds) > 0.300001:
        raise ValueError(f"{video.name} 视频时长为 {duration:g} 秒，预期 {expected_seconds:g} 秒")
    if frames < 3:
        raise ValueError(f"{video.name} 不足三帧，无法完成抽检")

    return _extract(video, paths, (0, frames // 2, frames - 1))


def boundary_frames(video: Path, output_dir: Path) -> list[Path]:
    """取开头和末尾约半秒的动作样本，包括真正相邻的两帧，按先后排列。"""
    _, layout, _, frames = _probe(video, count=True)
    if frames < 3:
        raise ValueError("片段不足三帧")
    fps = float(Fraction(layout[2]))
    distance = min(frames - 1, max(2, round(fps / 2)))
    offsets = {0, 1, distance // 2, distance}
    indices = sorted(offsets | {frames - 1 - i for i in offsets})
    paths = [output_dir / f"frame-{i:06d}.png" for i in indices]
    return _extract(video, paths, indices)


def _extract(video, paths, indices):
    if any(p.exists() or p.is_symlink() for p in paths):
        raise ValueError("目标抽帧文件已存在，请使用新目录")
    output_dir = paths[0].parent
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as tmp:
        select = "+".join(f"eq(n\\,{n})" for n in indices)
        _run("ffmpeg", "-n", "-xerror", *_input(video), "-map", "0:v:0",
             "-vf", f"select={select}", "-vsync", "0", "-threads", "1",
             "frame-%d.png", cwd=tmp)
        images = [Path(tmp) / f"frame-{i}.png" for i in range(1, len(paths) + 1)]
        if not all(p.is_file() and p.stat().st_size for p in images):
            raise ValueError("未能解码所选画面")
        for path, image in zip(paths, images):
            _publish(image, path)
    return paths


def concat_videos(videos: list[Path], output: Path, *,
                  windows: list[tuple[float, float]] | None = None) -> Path:
    """可按秒选取每段的 [起点, 终点)，同步裁切音画。成片通过时长校验后发布。"""
    if not videos or output.suffix.lower() != ".mp4":
        raise ValueError("请提供至少一个镜头，输出文件扩展名须为 .mp4")
    if output.exists() or output.is_symlink():
        raise ValueError(f"输出已存在，拒绝覆盖 {output.name}")
    clips = [_probe(path) for path in videos]
    if any(clip[1:3] != clips[0][1:3] for clip in clips):
        raise ValueError("镜头不兼容，请统一尺寸、像素宽高比、帧率、音轨数量、声道数和采样率")
    if windows is None:
        windows = [(0, clip[0]) for clip in clips]
    if len(windows) != len(clips):
        raise ValueError("每个镜头需要一个剪辑区间")
    for (start, end), clip in zip(windows, clips):
        if (any(type(t) not in (int, float) or not math.isfinite(t) for t in (start, end))
                or not 0 <= start < end <= clip[0]):
            raise ValueError("剪辑区间必须在素材时长内且起点小于终点")
    duration = sum(end - start for start, end in windows)
    audio = clips[0][2] is not None
    inputs, filters, tracks = [], [], []
    for i, path in enumerate(videos):
        inputs.extend(_input(path))
        start, end = windows[i]
        interval = f"start={start:.9f}:end={end:.9f}"
        filters.append(f"[{i}:v:0]setpts=PTS-STARTPTS,trim={interval},setpts=PTS-STARTPTS[v{i}]")
        tracks.append(f"[v{i}]")
        if audio:
            # AAC 末尾可能有填充采样，按每段画面时长对齐，防止接缝逐段漂移。
            filters.append(f"[{i}:a:0]asetpts=PTS-STARTPTS,apad,atrim={interval},"
                           f"asetpts=PTS-STARTPTS[a{i}]")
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
        if abs(seconds - duration) > max(0.05, 1.01 / float(Fraction(clips[0][1][2]))) or bool(track) != audio:
            raise ValueError("成片时长或音轨校验失败")
        _publish(staged, output)
    return output
