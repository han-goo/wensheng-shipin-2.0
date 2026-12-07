# Storyboard Templates · 分镜时序模板

> Pick one skeleton by `subject_class` and action complexity. Fill every slot
> with controlled-vocabulary terms. Do not change the slot order or skip slots.
>
> 按主体类型与动作复杂度选一套骨架，所有槽位只用受控词表填充，不调换顺序、不
> 留空槽。

## 1. One-Take Template · 一镜到底（默认，单一连续动作）

Use for: animal, product, landscape, single continuous person action.

Fixed 5-second skeleton (three beats):

```
BEAT 1 · 0–2 s · Establish
  Action:  <subject enters / holds starting state; smallest motion only>
  Camera:  <opening shot size + angle; primary move begins>
  VFX:     <only if the sentence requires it; otherwise "none">
  Sound:   <ambience establishes>

BEAT 2 · 2–4 s · Develop
  Action:  <core stated action unfolds, small physical amplitude>
  Camera:  <same primary move continues; no new contradictory move>
  VFX:     <as required>
  Sound:   <key SFX / action sound>

BEAT 3 · 4–5 s · Resolve
  Action:  <action settles; restrained ending, no FX pile-up>
  Camera:  <move eases to rest>
  VFX:     <as required>
  Sound:   <sound decays naturally>
```

Rules:
- One camera move across the whole take; it begins in Beat 1 and eases in Beat 3.
- Subject description is copied verbatim into every beat.
- Ending stays restrained: no sudden explosion, blinding light, or hero pose
  unless the user's sentence explicitly asks for it.

## 2. Multi-Shot Template · 多镜头（多个动作或有叙事弧）

Use when the sentence implies more than one distinct action or a beginning–
middle–end narrative. Default 3 shots for 5 s (do not exceed 4).

```
SHOT 1 · Establishing
  Shot size: <wide/medium>
  Composition: <where subject sits in frame; background elements>
  Camera move: <one controlled move>
  Action: <set scene and subject state>

SHOT 2 · Core action
  Shot size: <medium/close-up>
  Composition: <subject framing for the key action>
  Camera move: <one controlled move>
  Action: <the user's stated key action>

SHOT 3 · Resolution
  Shot size: <close-up or wide, matching emotional intent>
  Composition: <final framing>
  Camera move: <locked-off or easing move>
  Action: <resolution; restrained>
```

Each shot formula: shot size + composition + camera move + action. Maintain
explicit continuity: same outfit, lighting direction, and subject identity across
shots.

## 3. Subject-Class Skeletons · 主体骨架

### Animal · 动物（one-take）
- Beat 1: resting/breathing state, medium-close, eye-level.
- Beat 2: one small natural motion (ear twitch, tail, blink, slow turn).
- Beat 3: settles; subtle sound (purr / breath / ambient call).

### Product · 产品（one-take showcase）
- Beat 1: product centered, close-up, clean background, softbox key, stabilized.
- Beat 2: slow push-in or ≤15° orbit reveals material/texture and key detail.
- Beat 3: holds on hero angle; subtle designed SFX; no float.

### Landscape · 风景（one-take）
- Beat 1: wide/extreme wide, deep focus, establish scale.
- Beat 2: slow lateral dolly or push-in; one natural moving element (cloud,
  water, wind, light).
- Beat 3: movement eases; nature ambience only.

### Abstract / Scene-only · 抽象与纯场景（one-take）
Use when the sentence names no character or object — only a place, weather, or
mood (e.g. "雨夜的城市街道"). The setting itself is the subject.
- Beat 1: wide establishing shot, deep focus; state time, weather, and the
  strongest light source.
- Beat 2: slow lateral dolly or push-in; one weather/motion element (rain, mist,
  neon reflections, drifting steam, passing headlights).
- Beat 3: movement eases on a graphic composition; ambience only, no characters.
- Never add a person, vehicle, or animal the sentence did not mention.

### Person · 人物
- Single continuous action → one-take, medium shot, eye-level, breath-like float.
- Narrative action → multi-shot; map any emotion via visual-cause table.

### Talking-head · 口播
- Locked-off, subject faces lens, eye contact; no camera/phone visible in frame.
- Dialogue in quotes with tone and lip-sync; room tone underneath.

## 4. Long-Form Segmentation · 长片分段（> single-clip limit）

When the requested duration exceeds the single-clip limit:

1. Split into segments, each within the legal clip length (default 5 s).
2. Each segment gets its own complete prompt using the one-take or multi-shot
   template and only that segment's 2–3 beats.
3. Every segment opens with the continuity lock:
   "Segment N of a longer piece (X–Y s). Same subject, scene, lighting and
   texture as the previous segment; face, outfit and hairstyle stay identical."
4. When the platform supports a snapshot/continuation id, generate the next
   segment from the previous segment's snapshot to preserve continuity.
5. Keep subject wording verbatim across all segments; never re-describe it.
