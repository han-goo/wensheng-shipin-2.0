# Output Schema · 固定输出结构

> The final script always follows this exact seven-section structure in this
> order. It reads as one coherent, ready-to-paste script, not a JSON object.
> Keep section headers; fill every section; remove a parenthetical only when
> truly inapplicable (e.g. no dialogue).
>
> 最终脚本严格按此七段固定结构、此顺序输出，整体是一份连贯可直接粘贴的脚本，而
> 非 JSON。保留小标题，每段都要填；仅在确实不适用时才删除对应项。

## Fixed Skeleton · 固定骨架

```
生成一段 <duration>、<aspect ratio> 的 <style> 视频。

【主体与场景】
<subject: age/species/type, exact appearance, clothing/fur/color, hairstyle or
texture; scene: location, time, key props, background>

【镜头与运镜】
<one-take or multi-shot; shot size; angle; one primary camera move; handheld or
stabilized; lens/depth of field; any forbidden movement>

【时间节拍】
<beat/shot 1 · time range>
  动作：<action>
  镜头：<camera at this beat>
  特效：<VFX or 无>
  声音：<sound at this beat>
<beat/shot 2 · time range> ...
<beat/shot 3 · time range> ...

【声音】
<ambience, SFX, dialogue (in quotes with tone), music or 无配乐; lip-sync>

【画质与风格】
<realistic texture, color tone, lighting, grain/DOF, filmable visual-cause for
any emotion; no vague praise words>

【一致性】
<face/outfit/color/lighting identical across all beats; subject wording reused
verbatim; motion obeys physics with small amplitude>

【限制】
<attach the full fixed negative list from negative-prompts.md, plus any
case-specific bans>
```

## Compilation Rules · 编译规则

1. Output in the user's language. A Chinese sentence → Chinese script; an
   English sentence → English script.
2. Every value is either (a) the user's own word or (b) a default rule ID —
   nothing else.
3. Use controlled-vocabulary terms verbatim; do not paraphrase them.
4. Time ranges must stay within the single-clip limit; otherwise segment.
5. Always include the negative section; never omit it.
6. The result is one single script block the user can copy in one action.
