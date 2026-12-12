"""阿里云百炼北京地域。只有 run --execute 会创建此客户端。"""

import base64
from http.client import HTTPException
import io
import json
import os
import re
import time
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

from PIL import Image

from .review import build_messages, parse_review
from .storyboard import SIZES, VIEWS

MIB = 1024 * 1024
AIGC = "/api/v1/services/aigc/"


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _request(url, payload=None, headers=None, limit=2 * MIB):
    body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    req = Request(url, data=body, headers=headers or {})
    try:
        with build_opener(_NoRedirect).open(req, timeout=180) as response:
            data = response.read(limit + 1)
    except (OSError, HTTPException) as exc:
        status = getattr(exc, "code", "网络或读取超时")
        raise ValueError(f"百炼请求失败（{status}）。请先核实任务状态和用量，避免重复提交。") from None
    if not data or len(data) > limit:
        raise ValueError("百炼返回的文件为空或超过限制。")
    return data


def _download(url, limit):
    # 结果可能含临时签名。不记录链接，下载时不携带 API Key。
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not (parsed.hostname or "").endswith(".aliyuncs.com")
            or parsed.username is not None or parsed.port not in (None, 443)):
        raise ValueError("百炼返回的下载域名不符合预期。")
    return _request(url, limit=limit)


def _images(paths):
    result = {}
    for key, path in paths.items():
        if path.stat().st_size > 20 * MIB:
            raise ValueError(f"{key} 超过 20 MiB。")
        data = path.read_bytes()
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG")) as img:
            w, h = img.size
            if min(w, h) < 240 or max(w, h) > 8000 or not 1/8 <= w/h <= 8:
                raise ValueError(f"{key} 须为宽高 240–8000 像素、比例 1:8 至 8:1 的图片。")
            mime = Image.MIME[img.format]
            img.verify()
        result[key] = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
    return result


class Wan:
    mode = "wan"

    def __init__(self):
        workspace = os.getenv("DASHSCOPE_WORKSPACE_ID", "").strip()
        self.key = os.getenv("DASHSCOPE_API_KEY", "").strip()
        if not self.key or not re.fullmatch(r"[A-Za-z0-9-]{1,63}", workspace):
            raise ValueError("需要北京地域的 DASHSCOPE_WORKSPACE_ID 与 DASHSCOPE_API_KEY。")
        self.base = f"https://{workspace}.cn-beijing.maas.aliyuncs.com"

    def _api(self, path, payload=None, *, asynchronous=False):
        headers = {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"}
        if asynchronous:
            headers["X-DashScope-Async"] = "enable"
        return json.loads(_request(self.base + path, payload, headers))

    def review(self, stage, profile, prompt, paths):
        messages = build_messages(profile, prompt, _images(paths))
        reply = self._api("/compatible-mode/v1/chat/completions",
                          {"model": "qwen3-vl-plus", "messages": messages,
                           "temperature": 0, "enable_thinking": False})
        return parse_review(reply["choices"][0]["message"]["content"], stage)

    def generate(self, stage, shot, ratio, paths, directory, feedback):
        if stage not in ("keyframe", "video"):
            raise ValueError("生成阶段无效。")
        images = _images(paths)
        refs = [images[k] for k in VIEWS]
        if "previous_end" in images:
            refs.append(images["previous_end"])
        prompt = shot.get("keyframe", shot["prompt"]) if stage == "keyframe" else shot["prompt"]
        if feedback:
            prompt += "\n上次外观偏差，请修正：" + feedback[:300]
        if len(prompt) > 4800:
            raise ValueError("生成提示过长，请精简描述。")
        if stage == "keyframe":
            content = [{"image": ref} for ref in refs]
            content.append({"text": "仅绘制以下镜头开始瞬间的单幅关键帧，忽略声音和后续动作。\n" + prompt})
            reply = self._api(AIGC + "multimodal-generation/generation", {
                "model": "wan2.7-image",
                "input": {"messages": [{"role": "user", "content": content}]},
                "parameters": {"size": SIZES[ratio], "n": 1},
            })
            url = reply["output"]["choices"][0]["message"]["content"][0]["image"]
            return _download(url, 20 * MIB)

        media = [{"type": "reference_image", "url": ref} for ref in refs]
        media.append({"type": "first_frame", "url": images["keyframe"]})
        task_file = directory / "task.id"
        if not task_file.exists():
            response = self._api(AIGC + "video-generation/video-synthesis", {
                "model": "wan2.7-r2v",
                "input": {"prompt": prompt, "media": media},
                "parameters": {"duration": shot["seconds"], "resolution": "720P", "prompt_extend": False},
            }, asynchronous=True)
            task_file.write_text(response["output"]["task_id"], encoding="ascii")
        task = task_file.read_text(encoding="ascii")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", task):
            raise ValueError("视频任务编号无效。")
        for _ in range(80):
            result = self._api("/api/v1/tasks/" + task)["output"]
            status = result["task_status"]
            if status == "SUCCEEDED":
                return _download(result["video_url"], 128 * MIB)
            if status not in ("PENDING", "RUNNING"):
                raise ValueError(f"视频任务 {task} 未完成，请核对百炼控制台。可用 retake 指定重做本镜。")
            time.sleep(15)
        raise ValueError(f"视频任务 {task} 仍在排队或处理中。再次执行 run 可继续查询。")
