"""单角色分镜。计划与三视图一同校验，避免拿旧片段拼接新脚本。"""

import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from .characters import VIEWS, load_profile, register

SIZES = {"16:9": "1280*720", "9:16": "720*1280", "1:1": "1024*1024", "2.35:1": "1504*640"}
RULES = Path(__file__).resolve().parents[1] / "references" / "negative-prompts.md"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, data):
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    Path(f.name).replace(path)


def split_seconds(seconds):
    if type(seconds) is not int or not 2 <= seconds <= 600:
        raise ValueError("总时长须为 2 至 600 秒的整数。")
    count = (seconds + 4) // 5
    # 末段不能只有一秒，例如 11 秒拆成 5 + 4 + 2。
    result = [5] * (count - 1) + [seconds - 5 * (count - 1)]
    if result[-1] == 1:
        result[-2:] = [4, 2]
    return result


def _story(text):
    # 排除常见的交付要求，避免把“竖屏”“本地验收”等写成动作。
    text = re.sub(r"(?:时长|共)?\s*\d+\s*秒", "", text)
    parts = re.split(r"[，,。；]", text)
    meta = r"(?:竖屏|横屏|正方形|宽银幕|9:16|16:9|1:1|2\.35:1)$|(?:我有|已提供).*(?:三视图|设定图)|(?:请|帮我).*(?:分镜|验收)|.*(?:手动出片|本地验收)"
    return "，".join(s.strip() for s in parts if s.strip() and not re.fullmatch(meta, s.strip()))


def _actions(story, count):
    # 保留动作原文，能一一对应时按叙事顺序分配。其他情况只细分动作的进程。
    steps = [s.strip() for s in re.split(r"[，,。；]|然后|随后|最后", story) if s.strip()]
    if len(steps) == count and count > 1:
        return steps
    if count == 1:
        return [story]
    if re.search(r"奔跑|跑步|走路|散步|步行", story):
        return ["重心前移，迈出第一步"] + ["沿既定方向保持步频，手臂自然摆动"] * (count - 2) + [
            "保持运动方向，完成最后几步"]
    return ["建立人物位置，开始原句动作"] + ["接着上镜推进动作，不从头重复"] * (count - 2) + [
        "完成原句最后的动作"]


def make_shots(text, profile, seconds=None, ratio=None, actions=None):
    text = text.strip()
    if not text or len(text) > 600 or "\n" in text:
        raise ValueError("请输入不超过 600 字的一句话。")
    if seconds is None:
        durations = re.findall(r"(?<![\d.])(\d+)\s*秒", text)
        if len(durations) > 1 or re.search(r"\d+\.\d+\s*秒", text):
            raise ValueError("时长有歧义，请用 --seconds 指定总秒数。")
        seconds = int(durations[0]) if durations else 5
    lengths = split_seconds(seconds)
    if actions and (len(actions) != len(lengths) or
                    any(not a.strip() or len(a) > 300 or "\n" in a for a in actions)):
        raise ValueError(f"请提供 {len(lengths)} 个 --shot，每镜一句，限 300 字。")
    story = _story(text)
    if not story:
        raise ValueError("请在原句中描述人物的动作或场景。")
    actions = actions or _actions(story, len(lengths))
    if not ratio:
        ratio = next((r for r in SIZES if r in text), None)
        if not ratio:
            ratio = next((r for words, r in [(r"竖屏|手机|短视频", "9:16"), (r"方形|头像", "1:1"),
                                              (r"宽银幕|影院|电影", "2.35:1")]
                          if re.search(words, text)), "16:9")
    identity = profile["name"] + "，" + (profile["traits"] or "外形、发型、衣着与配饰以三视图为准")
    binding = "图1正面、图2侧面、图3背面展示同一角色。只出现一人，不画成三人或多格图。"
    camera = "固定机位" if re.search("固定|口播|对白", text) else "极缓慢推近"
    audio = "按原句的声音要求，保持环境底音连贯" if re.search(
        "说|对白|音乐|配乐|静音|无声|声音|旁白|音效", text) else "写实的现场环境音，无配乐"
    light = "光线方向与色温连续"
    if re.search("海边|海岸|户外|室外|沙滩|草地|公园", story) and not re.search(
            "光|夜|雨|阴|雾|晨|正午|黄昏|傍晚|日出|日落", story):
        light = "黄金时段自然光，暖琥珀色调，保持光向和地标位置"
    negative = RULES.read_text(encoding="utf-8").split("## 通用清单（英文")[0]
    limits = "\n".join(line for line in negative.splitlines() if line.startswith("- "))
    if not limits:
        raise ValueError("缺少中文负向清单。")
    shots, start = [], 0
    for i, length in enumerate(lengths, 1):
        end = start + length
        action = "从起始姿态进入动作" if i == 1 else "承接上镜的姿态、运动方向和速度"
        action += "，" + actions[i - 1]
        finish = "按原意收束，画面平稳" if end == seconds else "让动作自然延续，留出下一镜的接点"
        mid = length / 2
        memory = "图4只参考上镜结束时的姿态、场景与光向，人物仍以图1至图3为准。" if i > 1 else ""
        keyframe = (f"仅绘制第 {i} 镜起始瞬间，画幅 {ratio}。{identity}。{binding}{memory}"
                    f"全片场景与动作是“{story}”。本镜开场为{action}。"
                    f"遵循原句的机位、光线和风格，未指定时用中景平视，{light}。单幅无文字。")
        prompt = f"""生成 {length} 秒、{ratio} 的单镜头视频。全片第 {i}/{len(lengths)} 镜，仅演绎第 {start}–{end} 秒。
【主体与场景】
{identity}。全片原意为“{story}”。原句明确指定的风格、运镜、声音优先。
【镜头与运镜】
一镜到底。默认中景平视，35 毫米，自然景深，{camera}。
【时间节拍】
节拍 1 · 0–{mid:g} 秒
  主体：{identity}
  动作：{action}
  镜头：维持开场构图
  特效：默认无
  声音：{audio}
节拍 2 · {mid:g}–{length} 秒
  主体：{identity}
  动作：延续“{actions[i - 1]}”的结果，{finish}
  镜头：沿用同一运镜方向
  特效：默认无
  声音：{audio}
【声音】
{audio}。
【画质与风格】
默认写实，保留真实材质和高光暗部细节，{light}。
【一致性】
{binding}{memory}
【限制】
{limits}
- 不要更换服装、改变身体比例或左右翻转配饰。"""
        shots.append({"number": i, "seconds": length, "prompt": prompt, "keyframe": keyframe})
        start = end
    return ratio, shots


def plan(root, text, character_id="lead", name=None, views=None, traits=None,
         seconds=None, ratio=None, actions=None, reuse=None):
    if root.exists() and any(root.iterdir()):
        raise ValueError("请指定新的项目目录，已有项目用 run 继续。")
    if reuse is not None:
        if views or name or traits:
            raise ValueError("--reuse 复用原角色，不能同时修改三视图、名字或特征。")
        saved = load_profile(reuse, character_id)
        name, traits = saved["name"], saved["traits"]
        views = {key: reuse / saved["views"][key]["path"] for key in VIEWS}
    if not views or set(views) != set(VIEWS):
        raise ValueError("请提供正面、侧面和背面三张图，或用 --reuse 指向已有项目。")
    person = {"name": (name or "主角").strip(), "traits": (traits or "").strip()}
    if len(person["name"]) > 60 or len(person["traits"]) > 400 or "\n" in "".join(person.values()):
        raise ValueError("请输入单行的角色名称和特征，分别限 60 字和 400 字。")
    ratio, shots = make_shots(text, person, seconds, ratio, actions)
    profile = register(root, character_id, person["name"], views, person["traits"])
    info = {"version": 3, "character": profile, "ratio": ratio, "shots": shots}
    write_json(root / "plan.json", info)
    (root / "inbox").mkdir()
    guide = ["逐镜接续表", "每镜图1正面、图2侧面、图3背面。第一镜后另附上一镜通过的尾帧。"]
    cursor = 0
    for shot in shots:
        n = shot["number"]
        end = cursor + shot["seconds"]
        source = f"衔接第 {n - 1} 镜尾帧" if n > 1 else "建立场景"
        guide.append(f"{cursor}–{end} 秒　{n:03}.png → {n:03}.mp4　{source}")
        cursor = end
    guide += ["", "逐镜关键帧提示词", *(s["keyframe"] for s in shots)]
    (root / "关键帧.txt").write_text("\n".join(guide) + "\n", encoding="utf-8")
    (root / "分镜.txt").write_text("\n\n".join(s["prompt"] for s in shots) + "\n", encoding="utf-8")
    return info


def load_plan(root):
    data = (root / "plan.json").read_bytes()
    info = json.loads(data)
    if info["version"] != 3 or info["ratio"] not in SIZES or not info["shots"]:
        raise ValueError("分镜计划的版本、画幅或镜头无效。")
    profile = load_profile(root, info["character"]["id"])
    if profile != info["character"]:
        raise ValueError("角色档案与分镜绑定的三视图不一致。")
    for i, shot in enumerate(info["shots"], 1):
        if (shot["number"] != i or type(shot["seconds"]) is not int or not 2 <= shot["seconds"] <= 5
                or not isinstance(shot["prompt"], str) or not shot["prompt"].strip()):
            raise ValueError(f"第 {i} 镜计划无效。")
    return info, digest(data)
