# 文生视频 4.0 · Meta Muse 原图优先

**说一句你想拍什么，默认生成一条 10 秒视频。** 可以附人物、原创动漫角色或动物的三视图，也可以给一张拼图、多张不同角度的图，或者只写一句话。

[直接复制原图优先试用版](./muse.txt) · [打开完整指令](./SKILL.md) · [查看试拍方法](./docs/studio.md) · [查看 30 秒接续示例](./examples/character-lock-longform.md)

## 在 Muse 中开始

1. 在 [Meta Muse](https://muse.ai/) 新建对话，将[原图优先试用版 TXT](https://raw.githubusercontent.com/han-goo/wensheng-shipin-2.0/main/muse.txt) 全文粘贴进去，等待“已就绪”。习惯使用技能文件时，可以改用 [SKILL.md](./SKILL.md)，两份指令选一份即可。
2. 在同一对话里发送一句话。已有参考图时，随这句话一起上传即可。图片朝向没有固定顺序。
3. 例如，附上角色三视图后说 **“让她走到窗前，推开窗，回头朝我微笑。”** 不写时长就拍 10 秒。明确说“只要提示词”才单独写稿。

核心指令可独立使用，无需另配密钥、安装软件或运行命令。本仓库提供的是给 Muse 的创作指令。实际生成、续拍、查看画面和合成取决于当前对话能使用的工具。可参考 Meta 的[文件操作说明](https://www.meta.com/help/superintelligence/1331373868832401/)和[内置技能说明](https://www.meta.com/en-gb/help/superintelligence/2797651547267109/)。

## 看看它怎么拍

| 你的输入 | Muse 应如何处理 |
|---|---|
| [一张完整画面，轻微眨眼](./examples/first-frame.md) | 支持指定首帧时用原图直接起拍，检查第一次运动前后有没有走样 |
| [一句话，海边奔跑](./examples/girl-beach.md) | 直接拍一个连续镜头，保留起步后的动作和方向 |
| [一张猫的三联图](./examples/cat.md) | 三个角度对应同一只猫，开场就在窗台上 |
| [四张动漫角色参考图](./examples/animation.md) | 按转身角度参考原图，保持画风、头身比和袖口标记 |
| [同一人物的 30 秒视频](./examples/character-lock-longform.md) | 连续拍三段，检查落脚、扶栏和回头时的外观 |
| [雨夜街道 15 秒](./examples/city-rain.md) | 第二段接住水流和雨声，取所需的 5 秒 |

也可以拍[机械表](./examples/product.md)、[雪山湖泊](./examples/landscape.md)或[循环灯塔](./examples/lighthouse.md)。

## 先核对原图，再检查动作和接缝

10 秒以内优先一次完成。单张图已经符合开场时尽量直接起拍，三联图按朝向选择主参考。短片精简重复描述，仍核对开场、首次运动、中段、转面和末尾。如果视频工具无法接收图片，先说明限制并提供提示词，避免未经同意消耗次数。

长片按 10 秒分段。30 秒为三段，35 秒为三段加 5 秒结尾。每段都回看原图确定外观，同时用上一段的实际结尾判断接下来的姿势和速度。出现问题时优先修出错的一段，再检查与前后片段的衔接。生成结果仍可能走样，抽帧也会漏掉短暂变形。无法查看或合成时，应说明哪些部分尚未验证或完成。

[多视图参考](./references/character-consistency.md) · [动作时间线](./references/storyboard-templates.md) · [跨段接续](./references/continuity-and-stitching.md) · [离线验证范围](./evals/README.md)

为兼容旧链接，仓库地址和技能标识沿用原名。已使用旧版的用户请在新对话里加载 4.0，避免混入旧版的五秒分段规则。保留的媒体辅助函数仅供具备本地处理能力的执行环境使用。项目采用 [MIT 许可](./LICENSE)。
