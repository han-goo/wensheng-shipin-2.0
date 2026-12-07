# Text-to-Video 2.0 (文生视频2.0)

**Expand a single sentence — with zero follow-up questions — into a complete,
deterministic text-to-video script, and solve character consistency and
multi-segment continuity for long-form output.**

> This is the successor to [Text-to-Video 1.0](https://github.com/han-goo/one-line-to-video-script).
> 1.0 solved "one sentence → deterministic script". 2.0 adds the two problems 1.0
> left open: **characters change face**, and **stitched segments break apart**.

[中文文档](./README.md)

## Why 2.0

A single sentence specifies almost nothing visual. 1.0 collapses that randomness
with fixed rule tables and a closed vocabulary, so the same sentence expands the
same way every run. But when the script is actually generated, two more walls
appear:

- **Character consistency** — across shots and segments, faces drift and wardrobe
  changes.
- **Stitching continuity** — single clips have a hard limit (~10 s on Muse), so
  long pieces must be segmented, which introduces seam breaks and accumulating
  drift.

Neither is solved by "writing a more detailed prompt". They need mechanisms.

## What 2.0 adds

### Character consistency (`references/character-consistency.md`)

- **Character sheet spec**: 3–6 views (front / three-quarter / side / back),
  neutral background, even light, simple posture. Side and back views are exactly
  where a single reference image falls apart.
- **Anchor list**: extract 5–8 recognizable features into a **locked description
  block**.
- **Verbatim reuse**: that block appears unchanged in every shot and segment —
  rewording is the primary cause of face drift.
- **Re-anchor on the master**: every new shot anchors on the character sheet, not
  on the previous segment's last frame. The tail frame carries motion continuity;
  the master reference carries identity.
- **Three anchor levels**: L1 text (mandatory base) → L2 character-sheet
  reference → L3 multi-reference / LoRA / FaceID (escalation).

### Continuity & stitching (`references/continuity-and-stitching.md`)

- **Three mechanisms compared**: snapshot continuation (preferred), last-frame
  chaining (fallback), first-last-frame (no seam, for precise transitions).
- **Decision tree** by platform capability and composition-control needs.
- **Last *good* frame**: export a sharp, readable, unoccluded frame — not
  necessarily the final one.
- **Re-anchoring cadence**: every 2–3 segments, generate a new still from the
  master reference to reset accumulated drift.
- **Anchor lock**: camera/lens, subject placement, light direction and color
  temperature, key props, background landmarks stay fixed across segments.
- **Seam handling**: color matching + crossfade + uniform dimensions, with ffmpeg
  commands.

## Six-phase pipeline

| Phase | Purpose | Trigger |
|---|---|---|
| 0 · Character lock | sheet spec, anchor list, locked block | a person/animal/consistent subject appears |
| 1 · Intent parsing | extract only what the sentence states | always |
| 2 · Default resolution | fill gaps from the condition → default table | always |
| 3 · Storyboard | one-take or multi-shot skeleton, timed beats | always |
| 4 · Continuity strategy | segment, choose mechanism, schedule re-anchoring | request exceeds single-clip limit |
| 5 · Compile | seven-section structure + mandatory negatives | always |

Full workflow in [`SKILL.md`](./SKILL.md).

## Example

Input:

```
一个女孩在海边奔跑，15 秒
```

Output: character-sheet spec + locked description block + 3-segment plan +
complete script per segment + continuity mechanism + stitching checklist. See
[`examples/character-lock-longform.md`](./examples/character-lock-longform.md).

## Install

Clone the repo and place the directory where your agent loads skills, then
reference `SKILL.md`:

```bash
git clone https://github.com/han-goo/wensheng-shipin-2.0.git
```

You can also open `SKILL.md` and `references/` in any LLM client and paste a
sentence as the user message.

## Evals

```bash
export OPENAI_API_KEY="your-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"   # any compatible endpoint
python evals/run_evals.py
```

Each case is generated twice and compared for run-to-run similarity, then scored
against a 12-item checklist by a judge model. Details in
[`evals/README.md`](./evals/README.md).

## Limits — please read

- **Character consistency is probability, not a guarantee.** No prompt technique
  can force a platform to lock a face. The sheet and anchoring discipline raise
  the odds; they do not promise an outcome.
- **Built-in video models are weak at face locking.** For reliable identity, use a
  model with stronger multi-reference support, or LoRA / FaceID.
- **Seams and drift can be reduced, not eliminated.** Last-frame chaining always
  accumulates error; re-anchoring and color matching only mitigate it.
- **Audio, lip-sync and motion continuity cannot be judged from frames** — they
  require human review.

## Relationship to 1.0

| | 1.0 | 2.0 |
|---|---|---|
| One sentence → deterministic script | ✅ | ✅ |
| Character consistency | ❌ | ✅ |
| Multi-segment continuity | ❌ | ✅ |
| Eval items | 10 | 12 |

2.0 is fully self-contained and does not depend on 1.0.

## Contributing

Issues and pull requests are welcome. Add eval cases to `evals/cases.json` and
make sure the evals pass.

## License

[MIT](./LICENSE)
