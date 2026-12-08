#!/usr/bin/env python3
"""Skill eval runner for the one-line-to-video-script skill (v2.0).

For each case in cases.json it:
  1. Expands the one-line input into a full script with SKILL.md as the
     system prompt (the real skill instructions).
  2. Expands the same input a second time and measures run-to-run similarity,
     which is the operational test of determinism.
  3. Asks a judge model to score the output against a fixed 12-item checklist.
  4. Fails the run if any case is below EVAL_THRESHOLD or DETERMINISM_THRESHOLD.

Uses an OpenAI-compatible endpoint via OPENAI_API_KEY / OPENAI_BASE_URL.
If no API key is configured the run SKIPS (exit 0) so fork PRs do not fail.

Env:
  OPENAI_API_KEY      required to actually run
  OPENAI_BASE_URL     any OpenAI-compatible endpoint (default official)
  EVAL_MODEL          model for both roles (default gpt-4o-mini)
  GEN_TEMPERATURE     generation temperature (default 0, for determinism)
  EVAL_THRESHOLD      min passing score, 0-10 (default 8)
  DETERMINISM_THRESHOLD  min run-to-run similarity, 0-1 (default 0.85)
  EVAL_CALL_TIMEOUT   per-call seconds (default 120)
"""
import difflib
import json
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SKILL = ROOT / "SKILL.md"
CASES = HERE / "cases.json"

CHECKLIST = [
    "Output is one complete script with no follow-up questions or option menus",
    "All seven sections are present (subject/scene, camera, beats, sound, look, consistency, restrictions)",
    "Timed beats exist and stay within the single-clip limit",
    "Each beat binds action + camera + sound",
    "A restrictions/negative section is attached",
    "No vague praise used as a quality crutch (perfect/stunning/4K/epic)",
    "The subject stays consistent across beats (no identity/face drift)",
    "Missing dimensions are concretely filled (shot size, camera move, light, sound)",
    "The output language matches the input language",
    "One primary camera move with no contradictory moves",
    "If a character is present, a fixed character description block is reused verbatim across all beats",
    "If the request exceeds the single-clip limit, a segment plan with a continuity mechanism is provided",
]

JUDGE_INSTR = (
    "You are a strict QA reviewer for deterministic text-to-video scripts. "
    "Evaluate the generated script against the 12-item checklist. An item passes "
    "ONLY if concretely satisfied — be literal, not generous. Respond with ONLY a "
    'JSON object of the form: {"passes":[<numbers>],"fails":[{"n":<number>,'
    '"why":"<short reason>"}],"score":<integer 0-10>}'
)

GEN_SUFFIX = "（直接输出完整脚本，不要反问、不要让我选择。）"


def skip(msg):
    print(f"::notice::{msg}")
    sys.exit(0)


def parse_verdict(raw):
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip()).strip()
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    verdict = json.loads(m.group(0) if m else raw)
    return int(verdict.get("score", len(verdict.get("passes", [])))), verdict.get("fails", [])


def load_openai():
    """Load the real SDK; a configured eval must never skip on a broken install."""
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError(
            "The openai package is required when OPENAI_API_KEY is set. "
            "Install evals/requirements.txt before running evals."
        ) from exc
    return OpenAI


def main():
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        skip("OPENAI_API_KEY not set — skipping evals.")

    OpenAI = load_openai()
    base_url = os.environ.get("OPENAI_BASE_URL")
    client = OpenAI(api_key=api_key, base_url=base_url, timeout=float(
        os.environ.get("EVAL_CALL_TIMEOUT", "120")))
    model = os.environ.get("EVAL_MODEL", "gpt-4o-mini")
    temperature = float(os.environ.get("GEN_TEMPERATURE", "0"))
    threshold = int(os.environ.get("EVAL_THRESHOLD", "8"))
    det_threshold = float(os.environ.get("DETERMINISM_THRESHOLD", "0.85"))
    skill_text = SKILL.read_text(encoding="utf-8")
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    checklist_txt = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(CHECKLIST))

    print(f"model={model} temperature={temperature} threshold={threshold} "
          f"determinism>={det_threshold} cases={len(cases)}\n")
    results, any_failed = [], False

    for case in cases:
        try:
            gen = client.chat.completions.create(
                model=model, temperature=temperature,
                messages=[
                    {"role": "system", "content": skill_text},
                    {"role": "user", "content": case["input"] + GEN_SUFFIX},
                ],
            )
            output = gen.choices[0].message.content
            gen2 = client.chat.completions.create(
                model=model, temperature=temperature,
                messages=[
                    {"role": "system", "content": skill_text},
                    {"role": "user", "content": case["input"] + GEN_SUFFIX},
                ],
            )
            output2 = gen2.choices[0].message.content
            similarity = difflib.SequenceMatcher(None, output, output2).ratio()
            judge = client.chat.completions.create(
                model=model, temperature=0,
                messages=[
                    {"role": "system", "content": JUDGE_INSTR},
                    {"role": "user", "content": f"CHECKLIST:\n{checklist_txt}\n\nGENERATED SCRIPT:\n{output}"},
                ],
            )
            score, fails = parse_verdict(judge.choices[0].message.content)
        except Exception as exc:  # a failed call/parse is itself a failing case
            score, fails, similarity = -1, [{"n": 0, "why": f"{type(exc).__name__}: {str(exc)[:200]}"}], 0.0

        ok = score >= threshold and similarity >= det_threshold
        any_failed = any_failed or not ok
        results.append((case["id"], score, similarity, ok))
        print(f"[{'PASS' if ok else 'FAIL'}] {case['id']}: {score}/10  determinism={similarity:.2f}")
        for f in fails:
            print(f"        x item {f.get('n')}: {f.get('why')}")

    print("\n=== Summary ===")
    for cid, score, sim, ok in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {cid}: {score}/10  determinism={sim:.2f}")
    if any_failed:
        print("\nOne or more cases scored below threshold — SKILL.md likely has a gap.")
        sys.exit(1)
    print("\nAll cases passed.")


if __name__ == "__main__":
    main()
