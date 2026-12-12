"""在仓库根目录运行 python -m scripts.studio --help。"""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import sys

from .characters import VIEWS
from .pipeline import Manual, Pipeline
from .storyboard import SIZES, plan
from .wan import Wan


@contextmanager
def project_lock(root):
    lock = root / ".running"
    try:
        with lock.open("x", encoding="ascii") as handle:
            handle.write(str(os.getpid()))
    except FileExistsError:
        raise ValueError("该项目已在运行。若上次异常退出，请确认没有运行进程后移除项目的 .running。") from None
    try:
        yield
    finally:
        lock.unlink()


def parser():
    cli = argparse.ArgumentParser(description="文生视频 3.0 · 单角色三视图分镜与验收")
    commands = cli.add_subparsers(dest="command", required=True)
    new = commands.add_parser("plan", help="离线建档和生成分镜")
    new.add_argument("root", type=Path, help="新的项目目录")
    new.add_argument("text", help="一句话描述")
    new.add_argument("--id", default="lead", help="角色编号，默认 lead")
    new.add_argument("--name", help="角色名称")
    new.add_argument("--traits", help="从原图观察到的角色特征")
    new.add_argument("--reuse", type=Path, help="从另一项目复用同编号角色")
    for key, title in zip(VIEWS, ("正面", "侧面", "背面")):
        new.add_argument("--" + key, type=Path, help=title + "原图")
    new.add_argument("--seconds", type=int, help="总秒数，优先于原句中的时长")
    new.add_argument("--ratio", choices=SIZES, help="画幅")
    new.add_argument("--shot", action="append", help="每镜具体动作，按顺序重复使用")
    run = commands.add_parser("run", allow_abbrev=False, help="逐镜检查，继续未完成的项目")
    run.add_argument("root", type=Path, help="已有项目目录")
    mode = run.add_mutually_exclusive_group(required=True)
    mode.add_argument("--manual", action="store_true", help="本地导入并人工验收")
    mode.add_argument("--execute", action="store_true", help="授权将角色图、分镜和抽帧发给百炼并调用计费模型")
    run.add_argument("--retries", type=int, default=0, choices=(0, 1, 2), help="每一阶段拒绝后额外尝试次数，默认 0")
    redo = commands.add_parser("retake", help="在本地标记一镜待重做，保留旧版本")
    redo.add_argument("root", type=Path, help="已有项目目录")
    redo.add_argument("number", type=int, help="镜头编号，从 1 开始")
    redo.add_argument("--video-only", action="store_true", help="沿用已通过的关键帧")
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "plan":
            views = {k: getattr(args, k) for k in VIEWS if getattr(args, k)}
            info = plan(root, args.text, args.id, args.name, views, args.traits,
                        args.seconds, args.ratio, args.shot, args.reuse)
            shots = info["shots"]
            print(f"已离线生成 {len(shots)} 镜，共 {sum(s['seconds'] for s in shots)} 秒，画幅 {info['ratio']}。")
            print(f"请查看 {root / '分镜.txt'} 和同目录的关键帧.txt。生成前请核对逐镜动作、时长和三视图。")
            return 0
        with project_lock(root):
            pipeline = Pipeline(root)
            if args.command == "retake":
                pipeline.retake(args.number, args.video_only)
                print(f"已标记第 {args.number} 镜。下次 run 时重做，人工模式请先更新对应的 inbox 文件。")
            else:
                if args.execute:
                    print("已启用百炼，未完成的生成和评审可能产生费用。")
                result = pipeline.run(Wan() if args.execute else Manual(root), args.retries)
                print(f"已合成 {result}。请连续回放检查接缝、运动、声音和口型。")
        return 0
    except (KeyError, IndexError, TypeError, AttributeError):
        print("项目数据或服务响应格式异常，请核对文件与任务状态。", file=sys.stderr)
    except (ValueError, OSError) as error:
        print(f"已停止。{error}", file=sys.stderr)
    except (EOFError, KeyboardInterrupt):
        print("已暂停。可用 run 继续。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
