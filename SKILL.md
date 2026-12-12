---
name: wensheng-shipin-v2
description: >-
  文生视频 3.0。把一句话直接写成适合 Muse 的完整分镜脚本。涉及同一人物的连续镜头时，
  给出三视图绑定和接续方案。用户提供单人正侧背三图并要求制作视频时，可用本地工具规划、逐镜验收和拼接。
license: MIT
metadata:
  version: "3.0.0"
  platforms: "linux, macos, windows"
  tags: "text-to-video, prompt-expansion, deterministic, character-consistency, continuity, storyboard, muse"
---

# 文生视频 3.0

## 选择路径

- **一句话写脚本**。默认走下面的六阶段流程，直接交付七段脚本。没有图片也能完成。不虚构已看到的特征或实测结果。
- **已有参考图**。能看到图时按正面五官、正侧面轮廓和背面发型衣着分工，明确三图属于同一人。图片缺失、合在一张或角度存疑时，仍交付脚本并列出待核对项，不将其标成三视图已通过。
- **单角色制作**。用户需要本地项目或实际出片时，再读[三视图操作指南](./docs/studio.md)。已提供独立三图可离线运行 `plan`。将每段具体动作按顺序传入 `--shot`，把辨识特征写入 `--traits`。脚本本身不需要安装依赖。
- **验收与费用**。手动使用 Muse 时逐镜提供素材与检查项。只有用户明确授权向阿里云百炼传图和计费调用时才用 `run --execute`。默认不额外重试。审查存疑时停在当前步骤，保留已通过内容。交付时区分脚本、已生成文件、检查记录和待人工确认的细节。

## 硬约束

1. **零追问**：脚本只需一句话。参考图与已指定的拍摄条件直接使用，不追问缺省项。
2. **一份完整脚本**：总是输出完整脚本，不输出半成品或问题清单。
3. **确定可复现**：同一句话每次运行结果基本一致；缺失维度一律由固定规则
   补全，不自由发挥。
4. **忠于原句**：保留用户明说的主体、动作与意图；规则只能补充未指定维度，
   不得与原句冲突。
5. **不承诺逐帧一致**：角色卡与固定描述有助于减少外观变化，最终效果需要人工核对。

## 核心原则

按固定规则补充信息。脚本中未指定的维度沿用规则表与模板。

## 六阶段管线（按序执行）

### 第 0 阶段 · 角色锁定（条件触发）

**触发条件**：句子里出现人物、动物或需要跨镜头保持一致的主体。

1. 按 [`references/character-consistency.md`](./references/character-consistency.md)
   §2 生成角色卡规范（3–6 视图：正面 / 四分之三 / 侧面 / 背面）。
2. 按 §3 提取 **5–8 个特征锚点**，写成一段**固定人物描述块**（§4）。
3. 该描述块在后续所有镜头、所有分段中**逐字复用**，一个字不改。
4. 每镜都绑定同一套正侧背原图。前一镜通过检查的尾帧只帮助接续。关键帧先与原图比对，再用作该镜首帧。逐镜检查首中尾帧和相邻接缝，复核可见特征。背面看不到脸时不要臆测。

不涉及主体一致性时（纯风景、纯产品、纯场景）跳过本阶段。

### 第 1 阶段 · 意图解析（只抽取，不发散）

从原句中抽取已明确的内容，结构化为：

- `subject` / `subject_class`（person / animal / product / landscape / abstract）
- `action`、`scene`、`time`、`style_hint`、`aspect_hint`
- `is_long_form`：请求时长是否超过单条上限

未说明的字段留空，交给第 2 阶段补全，此时不猜。

### 第 2 阶段 · 缺省规则补全

对每个空字段，按
[`references/default-rules.md`](./references/default-rules.md) 的“条件 →
固定默认值”查找表补全。规则带稳定 ID，可回溯。

- 未指定运镜 → 极缓慢推近
- 室内白天未指定光 → 柔和窗边侧光；户外 → 黄金时段自然光
- 未指定时长 → 5 秒；未指定声音 → 写实环境音、无配乐

### 第 3 阶段 · 分镜编排

按 `subject_class` 与动作复杂度，从
[`references/storyboard-templates.md`](./references/storyboard-templates.md)
选择骨架：

- 单一连续动作 → **一镜到底**模板，按时间切片
- 多个动作或叙事弧 → **多镜头**模板

所有槽位只用
[`references/controlled-vocabulary.md`](./references/controlled-vocabulary.md)
的封闭词表填充；每个时间片绑定 **动作 + 镜头 +（特效）+ 声音**。

### 第 4 阶段 · 接续策略（条件触发）

**触发条件**：`is_long_form = true`（请求时长超过单条上限），或多段拼接。

按 [`references/continuity-and-stitching.md`](./references/continuity-and-stitching.md)
执行：

1. **拆段**：每段不超过单条上限（默认 5 秒），每段 2–3 个节拍。
2. **选机制**：平台支持 snapshot → 用 snapshot；需精确控制起止构图 → 首尾帧；
   否则尾帧续接。
3. **段首声明**：每段开头写明“本段为长片第 N 段（X–Y 秒），延续上一段的
   同一人物/场景/光线/质感，人物服装发型面容严格保持一致”。
4. **校正**：脚本标注何处回看角色卡。三视图制作时每一段都用原图生成和审核关键帧。
5. **锚点锁定**：机位镜头、主体位置、光向色温、关键道具、背景地标五类
   锚点跨段不变。

单条短片跳过本阶段。

### 第 5 阶段 · 编译输出

严格按 [`references/output-schema.md`](./references/output-schema.md) 的七段
固定结构组装，并强制附加
[`references/negative-prompts.md`](./references/negative-prompts.md) 的负向清单。
返回一份连贯、可直接粘贴的脚本。

## 输出契约

- 恰好一份完整脚本，语言与输入一致（中文句 → 中文脚本，英文句 → 英文脚本）。
- 七段齐全：主体场景 / 镜头运镜 / 时间节拍 / 声音 / 画质风格 / 一致性 / 限制。
- 涉及人物时，固定人物描述块在每个节拍中逐字出现。
- 长片时，附分段表与接续机制说明（哪段用 snapshot、哪段用尾帧、何处重锚定）。
- 每个取值都能回溯到原句或某个带编号的默认规则。

## 操作纪律

1. 生成温度趋近 0（≤ 0.2），减少重复生成时的变化；同一概念不随机替换同义词。
2. 人物描述**逐字复用**，避免无意改变外观设定。
3. 时间片不超单条上限；超了就分段，不要写 15–30 秒的长轴（模型会压缩）。
4. 用具体锚点替代空泛赞美：写清镜头与灯光，而不是“电影感 / 震撼 / 4K”。
5. 把抽象情绪翻译成可拍摄的视觉原因（模型画不出“孤独”，只画得出“空房间里
   独自坐着的人”）。
6. 负向清单强制附加，不可省略。
7. 不承诺未经验证的效果；音频、口型、动态细节列入待用户终验。

## 文件索引

| 文件 | 作用 |
|---|---|
| [`references/default-rules.md`](./references/default-rules.md) | 缺省规则查找表（带编号的规则） |
| [`references/controlled-vocabulary.md`](./references/controlled-vocabulary.md) | 封闭受控词表 |
| [`references/storyboard-templates.md`](./references/storyboard-templates.md) | 一镜到底 / 多镜头时序骨架 |
| [`references/output-schema.md`](./references/output-schema.md) | 七段固定输出结构 |
| [`references/negative-prompts.md`](./references/negative-prompts.md) | 强制负向清单 |
| [`references/character-consistency.md`](./references/character-consistency.md) | 角色卡、锚定清单、重锚定、能力边界 |
| [`references/continuity-and-stitching.md`](./references/continuity-and-stitching.md) | 三种接续机制、好帧筛选、接缝处理 |
| [`examples/`](./examples/) | 各类型完整示例（含角色锁定示例） |
| [`evals/`](./evals/) | 完整性与确定性自动评测 |
