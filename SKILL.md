---
name: wensheng-shipin-v2
description: >-
  文生视频2.0：把一句话零追问扩展成完整、确定性高的文生视频脚本，并新增
  人物一致性（角色卡 + 多视图锚定）与多段拼接连贯性（接续策略 + 重锚定）能力。
  Muse 优先，适配 Sora / Veo / Seedance / Kling。
version: 2.0.0
license: MIT
platforms: [linux, macos, windows]
tags: [text-to-video, prompt-expansion, deterministic, character-consistency, continuity, storyboard, muse]
---

# 文生视频2.0 · 单句确定性视频脚本引擎

## Purpose

把用户的一句话，扩展成一份**完整、自洽、可复现**的文生视频脚本；当句子涉及
人物或多段长片时，同时给出**人物一致性方案**与**拼接连贯性方案**。定稿即可
直接粘贴到 Muse 等模型使用。

相比 1.0（单句 → 确定性脚本），2.0 补上了两个 1.0 未解决的核心问题：
人物会变脸、多段拼接会断裂。

## Hard Constraints · 硬约束

1. **零追问**：不要求用户选选项、填字段或澄清。那句话是唯一输入。
2. **一份完整脚本**：总是输出完整脚本，不输出半成品或问题清单。
3. **确定可复现**：同一句话每次运行结果基本一致；缺失维度一律由固定规则
   补全，不自由发挥。
4. **忠于原句**：保留用户明说的主体、动作与意图；规则只能补充未指定维度，
   不得与原句冲突。
5. **不承诺锁脸**：人物一致性是概率不是保证。脚本给的是把概率抬高的纪律，
   不是效果承诺。

## Core Principle · 核心原则

把扩展当成**规则推理**，而不是创作。模型只负责听懂那句话；缺失的维度全部由
规则表与模板确定性补全。

## Pipeline · 六阶段管线（按序执行）

### Phase 0 · Character Lock · 角色锁定（条件触发）

**触发条件**：句子里出现人物、动物或需要跨镜头保持一致的主体。

1. 按 [`references/character-consistency.md`](./references/character-consistency.md)
   §2 生成角色卡规范（3–6 视图：正面 / 四分之三 / 侧面 / 背面）。
2. 按 §3 提取 **5–8 个特征锚点**，写成一段**固定人物描述块**（§4）。
3. 该描述块在后续所有镜头、所有分段中**逐字复用**，一个字不改。

不涉及主体一致性时（纯风景、纯产品、纯场景）跳过本阶段。

### Phase 1 · Intent Parsing · 意图解析（只抽取，不发散）

从原句中抽取已明确的内容，结构化为：

- `subject` / `subject_class`（person / animal / product / landscape / abstract）
- `action`、`scene`、`time`、`style_hint`、`aspect_hint`
- `is_long_form`：请求时长是否超过单条上限

未说明的字段留空，交给 Phase 2 补全，此时不猜。

### Phase 2 · Default Rule Resolution · 缺省规则补全

对每个空字段，按
[`references/default-rules.md`](./references/default-rules.md) 的“条件 →
固定默认值”查找表补全。规则带稳定 ID，可回溯。

- 未指定运镜 → 极缓慢推近（最安全、失败率最低）
- 室内白天未指定光 → 柔和窗边侧光；户外 → 黄金时段自然光
- 未指定时长 → 5 秒；未指定声音 → 写实环境音、无配乐

### Phase 3 · Storyboard Assembly · 分镜编排

按 `subject_class` 与动作复杂度，从
[`references/storyboard-templates.md`](./references/storyboard-templates.md)
选择骨架：

- 单一连续动作 → **一镜到底**模板，按时间切片
- 多个动作或叙事弧 → **多镜头**模板

所有槽位只用
[`references/controlled-vocabulary.md`](./references/controlled-vocabulary.md)
的封闭词表填充；每个时间片绑定 **动作 + 镜头 +（特效）+ 声音**。

### Phase 4 · Continuity Strategy · 接续策略（条件触发）

**触发条件**：`is_long_form = true`（请求时长超过单条上限），或多段拼接。

按 [`references/continuity-and-stitching.md`](./references/continuity-and-stitching.md)
执行：

1. **拆段**：每段不超过单条上限（默认 5 秒），每段 2–3 个节拍。
2. **选机制**：平台支持 snapshot → 用 snapshot；需精确控制起止构图 → 首尾帧；
   否则尾帧续接。
3. **段首声明**：每段开头写明“本段为长片第 N 段（X–Y 秒），延续上一段的
   同一人物/场景/光线/质感，人物服装发型面容严格保持一致”。
4. **重锚定**：每 2–3 段用主参考（角色卡）+ 场景描述生成一张新静图重置漂移。
5. **锚点锁定**：机位镜头、主体位置、光向色温、关键道具、背景地标五类
   锚点跨段不变。

单条短片跳过本阶段。

### Phase 5 · Compile · 编译输出

严格按 [`references/output-schema.md`](./references/output-schema.md) 的七段
固定结构组装，并强制附加
[`references/negative-prompts.md`](./references/negative-prompts.md) 的负向清单。
返回一份连贯、可直接粘贴的脚本。

## Output Contract · 输出契约

- 恰好一份完整脚本，语言与输入一致（中文句 → 中文脚本，英文句 → 英文脚本）。
- 七段齐全：主体场景 / 镜头运镜 / 时间节拍 / 声音 / 画质风格 / 一致性 / 限制。
- 涉及人物时，固定人物描述块在每个节拍中逐字出现。
- 长片时，附分段表与接续机制说明（哪段用 snapshot、哪段用尾帧、何处重锚定）。
- 每个取值都能回溯到原句或某个带编号的默认规则。

## Operating Rules · 操作纪律

1. 生成温度趋近 0（≤ 0.2），保证可复现；同一概念不随机替换同义词。
2. 人物描述**逐字复用**，改写是变脸第一诱因。
3. 时间片不超单条上限；超了就分段，不要写 15–30 秒的长轴（模型会压缩）。
4. 用具体锚点替代空泛赞美：写清镜头与灯光，而不是“电影感 / 震撼 / 4K”。
5. 把抽象情绪翻译成可拍摄的视觉原因（模型画不出“孤独”，只画得出“空房间里
   独自坐着的人”）。
6. 负向清单强制附加，不可省略。
7. 不承诺未经验证的效果；音频、口型、动态细节列入待用户终验。

## Reference Index · 文件索引

| 文件 | 作用 |
|---|---|
| [`references/default-rules.md`](./references/default-rules.md) | 缺省规则查找表（49 条带 ID 规则） |
| [`references/controlled-vocabulary.md`](./references/controlled-vocabulary.md) | 封闭受控词表 |
| [`references/storyboard-templates.md`](./references/storyboard-templates.md) | 一镜到底 / 多镜头时序骨架 |
| [`references/output-schema.md`](./references/output-schema.md) | 七段固定输出结构 |
| [`references/negative-prompts.md`](./references/negative-prompts.md) | 强制负向清单 |
| [`references/character-consistency.md`](./references/character-consistency.md) | **2.0 新增**：角色卡、锚定清单、重锚定、能力边界 |
| [`references/continuity-and-stitching.md`](./references/continuity-and-stitching.md) | **2.0 新增**：三种接续机制、好帧筛选、接缝处理 |
| [`examples/`](./examples/) | 各类型完整示例（含角色锁定示例） |
| [`evals/`](./evals/) | 完整性与确定性自动评测 |
