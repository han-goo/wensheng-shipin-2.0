# Default Rules · 缺省规则查找表

> Every dimension the user did **not** state is resolved here, not invented.
> Each rule has a stable ID for traceability. The first matching condition wins;
> rules are evaluated top to bottom. The user's explicit words always override
> these defaults.
>
> 用户没说的维度一律查本表，不自由发挥。规则带稳定 ID 便于回溯；自上而下取首个
> 命中项；用户明确说出的内容永远优先于默认值。

## 1. Duration · 时长

| ID | Condition | Fixed default |
|---|---|---|
| R-DUR-01 | no duration stated | 5 seconds |
| R-DUR-02 | duration stated | keep user value, rounded to a legal single-clip length |
| R-DUR-03 | requested > single-clip limit | split into segments (see storyboard-templates §4) |

## 2. Aspect Ratio · 画幅

| ID | Condition | Fixed default |
|---|---|---|
| R-ASP-01 | no aspect / platform stated | 16:9 |
| R-ASP-02 | phone / short-video / Reels / TikTok / 竖屏 hint | 9:16 |
| R-ASP-03 | square / avatar / 方形 hint | 1:1 |
| R-ASP-04 | cinema / film / 宽银幕 hint | 2.35:1 |

## 3. Shot Size · 景别（by subject_class）

| ID | subject_class | Fixed default opening shot |
|---|---|---|
| R-SHT-01 | person | medium shot |
| R-SHT-02 | animal | medium-close shot |
| R-SHT-03 | product | close-up |
| R-SHT-04 | landscape | wide shot |
| R-SHT-05 | abstract | symbolic wide shot |

If the action implies scale (e.g. "vast", "tiny"), adjust within the controlled
vocabulary but keep the default framing as the opening.

## 4. Angle & Height · 机位角度

| ID | Condition | Fixed default |
|---|---|---|
| R-ANG-01 | no angle stated | eye-level, subject height |
| R-ANG-02 | product | slight 15° high angle (tabletop showcase) |
| R-ANG-03 | grand / monumental / 宏大 hint | low angle |
| R-ANG-04 | aerial / 俯瞰 / bird's-eye hint | top-down |

## 5. Camera Movement · 运镜

| ID | Condition | Fixed default |
|---|---|---|
| R-MOV-01 | no movement stated | very slow push-in |
| R-MOV-02 | product showcase | slow push-in + subtle orbit (≤ 15°) |
| R-MOV-03 | landscape | slow lateral dolly or push-in |
| R-MOV-04 | dialogue / talking-head | locked-off, no movement |
| R-MOV-05 | chase / 追逐 hint | handheld follow |
| R-MOV-06 | first-person / POV hint | POV handheld, head-height |

Default movement is always smooth and small; large motion is never invented.

## 6. Camera Rhythm & Feel · 镜头节奏

| ID | Condition | Fixed default |
|---|---|---|
| R-RHY-01 | no rhythm stated | steady, slow |
| R-RHY-02 | live-action realism | extremely subtle breath-like float |
| R-RHY-03 | product / clean commercial | perfectly stabilized, no float |

## 7. Lighting · 光线（by setting & time）

| ID | Condition | Fixed default |
|---|---|---|
| R-LIT-01 | indoor, daytime, no light stated | soft warm side light through window |
| R-LIT-02 | indoor, night | warm practical key + soft ambient |
| R-LIT-03 | outdoor, no light stated | golden-hour natural light |
| R-LIT-04 | outdoor, overcast / 阴天 | soft diffused overcast light |
| R-LIT-05 | product / studio | large softbox key + gentle rim, neutral |
| R-LIT-06 | night exterior | cool moonlight + practical points |
| R-LIT-07 | dramatic / 悬疑 hint | single hard key, deep shadows |

## 8. Color Tone · 色调

| ID | Condition | Fixed default |
|---|---|---|
| R-COL-01 | no tone stated | natural, low-saturation |
| R-COL-02 | golden-hour match (R-LIT-03) | warm amber |
| R-COL-03 | night-exterior match (R-LIT-06) | cool blue |
| R-COL-04 | tech / sci-fi hint | teal-and-orange |
| R-COL-05 | retro / vintage hint | faded warm, lifted blacks |
| R-COL-06 | noir / 黑色电影 hint | high-contrast desaturated |

## 9. Style & Look · 风格质感

| ID | Condition | Fixed default |
|---|---|---|
| R-STY-01 | no style stated | realistic cinematic, live-action |
| R-STY-02 | anime / 动画 hint | stylized animation |
| R-STY-03 | documentary hint | handheld observational realism |
| R-STY-04 | luxury / 高端 hint | minimalist premium, clean negative space |

## 10. Lens & Depth of Field · 镜头与景深

| ID | Condition | Fixed default |
|---|---|---|
| R-LEN-01 | no lens stated | 35 mm, natural depth |
| R-LEN-02 | product / portrait | 50–85 mm, shallow depth of field |
| R-LEN-03 | landscape | 24–35 mm, deep focus |
| R-LEN-04 | epic / large scene | simulated IMAX, anamorphic widescreen |

## 11. Sound · 声音

| ID | Condition | Fixed default |
|---|---|---|
| R-SND-01 | no sound stated | realistic production ambience, no music |
| R-SND-02 | product / commercial | subtle designed SFX, light ambient bed |
| R-SND-03 | landscape / nature | environmental nature sound only |
| R-SND-04 | dialogue present | clear dialogue + matching room tone, lip-sync |
| R-SND-05 | music / 配乐 hint | genre-matched score, low under dialogue |

## 12. Quality Anchors · 画质锚点

| ID | Dimension | Fixed default |
|---|---|---|
| R-QA-01 | texture | real skin/fur/material texture, no airbrushing |
| R-QA-02 | exposure | balanced, retain highlight & shadow detail |
| R-QA-03 | consistency | same face/outfit/color/light across all beats |
| R-QA-04 | motion physics | motion obeys physics, small amplitude, no abrupt jumps |

## Resolution Order · 解析顺序

1. Apply user's explicit values (never override).
2. Detect `subject_class` → apply §3–§4.
3. Detect setting/time → apply §7–§8.
4. Fill remaining dimensions from §1, §2, §5, §6, §9–§12.
5. If two rules conflict, the more specific condition (more matched hints) wins;
   otherwise the lower ID wins. This tie-break is itself deterministic.
