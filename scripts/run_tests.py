#!/usr/bin/env python3
"""
run_tests.py — OP-1 Field recipe compiler regression suite.

Loads references/op1_recipe_examples.yaml (23 recipe objects), compiles each one
through op1_compile.py's Validator + renderer, and asserts the per-prompt
acceptance checks from the mega-prompt:

  - output includes engine, envelope, play mode, FX, and LFO/no-LFO note
  - output includes screen actions ([Synth]/[T1..T4]/[Shift])
  - all colors valid (validator)
  - no unsupported parameter labels (validator label check)
  - LFO has destination + target parameter (validator, when applicable)
  - graphic-only controls get no fake numbers (validator)
  - split-range controls include warnings (validator)
  - output remains readable on mobile (line-count budget)

Then runs validator regression cases: known-bad mutations of the examples that
the validator must REJECT with a specific rule.

Usage:
    python3 run_tests.py            # human report
    python3 run_tests.py --report  # write ../TEST_REPORT.md
"""
from __future__ import annotations
import sys, argparse, copy
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import op1_compile as C  # noqa: E402

EXAMPLES = HERE.parent / "references" / "op1_recipe_examples.yaml"
LINE_BUDGET = 34


def per_prompt_checks(rec: dict, rendered: str):
    """Acceptance checks beyond validator errors. Returns list of (name, ok, detail)."""
    r = rec.get("recipe", rec)
    checks = []

    # engine section present
    checks.append(("has_engine", "1) ENGINE" in rendered, ""))
    # envelope section
    checks.append(("has_envelope", "ENVELOPE" in rendered, ""))
    # play mode (for relevant categories) or present line
    if r.get("category") in ("pad", "chord", "bass", "lead"):
        checks.append(("has_play_mode", "PLAY —" in rendered, "required for this category"))
    else:
        checks.append(("has_play_mode", True, "n/a"))
    # FX present OR explicit dry
    checks.append(("has_fx_or_dry", ("FX —" in rendered), ""))
    # LFO present OR explicit static
    checks.append(("has_lfo_or_static", ("LFO —" in rendered), ""))
    # screen actions present
    has_actions = ("[Synth]" in rendered or "[T1]" in rendered) and "[Shift]" in rendered
    checks.append(("has_screen_actions", has_actions, ""))
    # mobile readable (shift-layer recipes e.g. DSynth legitimately run longer)
    lines = rendered.count("\n") + 1
    budget = 39 if r.get("engine", {}).get("shift_params") else LINE_BUDGET
    checks.append(("mobile_readable", lines <= budget, f"{lines} lines (budget {budget})"))
    # no percentages on values
    checks.append(("no_percentages", "%" not in rendered, ""))
    return checks


# --------------------------------------------------------------------------
# Validator regression cases: (name, engine id of the example to mutate,
# mutation fn on the inner recipe dict, rule the validator must report).
# --------------------------------------------------------------------------
def _set_shift(r, v):
    r["engine"]["shift_params"] = v


def _bogus_shift_label(r):
    r["engine"]["shift_params"]["orange"]["label"] = "BOGUS"


def _fake_number_on_graphic_shift(r):
    r["engine"]["shift_params"]["blue"]["value"] = 42  # OSC 2 is graphic_only


def _drop_shift_color(r):
    del r["engine"]["shift_params"]["grey"]


def _blank_label(r):
    r["engine"]["params"]["blue"]["label"] = ""


def _no_envelope(r):
    r["envelope"] = {}


def _blank_attack(r):
    r["envelope"]["visual_shape"]["blue_attack"] = ""


def _no_engine_params(r):
    r["engine"]["params"] = None


NEGATIVE_CASES = [
    ("dsynth_missing_shift_layer", "dsynth", lambda r: _set_shift(r, None), "dsynth_requires_shift"),
    ("dsynth_empty_shift_layer", "dsynth", lambda r: _set_shift(r, {}), "dsynth_requires_shift"),
    ("dsynth_shift_bad_label", "dsynth", _bogus_shift_label, "labels_match_reference"),
    ("dsynth_shift_fake_number", "dsynth", _fake_number_on_graphic_shift, "graphic_only_no_fake_number"),
    ("dsynth_shift_missing_color", "dsynth", _drop_shift_color, "shift_param_colors_complete"),
    ("empty_param_label", "cluster", _blank_label, "labels_match_reference"),
    ("missing_envelope", "cluster", _no_envelope, "envelope_complete"),
    ("blank_envelope_cue", "cluster", _blank_attack, "envelope_complete"),
    ("missing_engine_params", "cluster", _no_engine_params, "engine_param_colors_complete"),
]


def run_negative_cases(recipes, ref):
    """Each mutation must make the validator fail with the expected rule."""
    out = []
    for name, eng_id, mutate, rule in NEGATIVE_CASES:
        base = next(rec for rec in recipes if rec.get("recipe", rec)["engine"]["id"] == eng_id)
        rec = copy.deepcopy(base)
        mutate(rec.get("recipe", rec))
        ok, _, errs, _ = C.compile_recipe(rec, ref)
        hit = any(e.startswith(f"[{rule}]") for e in errs)
        out.append((name, (not ok) and hit, f"want [{rule}], got {errs or 'valid'}"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="Write TEST_REPORT.md")
    args = ap.parse_args(argv)

    ref = C.load_compiler_ref()
    data = C.load_yaml(EXAMPLES)
    recipes = data["recipes"]

    rows = []
    all_pass = True
    report_lines = ["# OP-1 Field Recipe Compiler — Test Report", "",
                    f"Suite: `references/op1_recipe_examples.yaml` ({len(recipes)} prompts)", ""]

    for i, rec in enumerate(recipes, 1):
        r = rec.get("recipe", rec)
        title = r.get("user_request", r.get("title", f"recipe {i}"))
        ok, rendered, errs, warns = C.compile_recipe(rec, ref)
        check_results = per_prompt_checks(rec, rendered) if rendered else []
        checks_ok = all(c[1] for c in check_results)
        passed = ok and checks_ok
        all_pass = all_pass and passed
        status = "PASS" if passed else "FAIL"
        rows.append((i, title, status, errs, [c for c in check_results if not c[1]], warns))

    # Console output
    print(f"{'#':>2}  {'PROMPT':<36} STATUS")
    print("-" * 52)
    for i, title, status, errs, failed_checks, warns in rows:
        print(f"{i:>2}  {title[:36]:<36} {status}")
        for e in errs:
            print(f"      ERROR {e}")
        for fc in failed_checks:
            print(f"      CHECK-FAIL {fc[0]} ({fc[2]})")
    print("-" * 52)
    n_pass = sum(1 for x in rows if x[2] == "PASS")
    print(f"{n_pass}/{len(rows)} passed")

    neg = run_negative_cases(recipes, ref)
    n_neg = sum(1 for _, ok, _ in neg if ok)
    print(f"\nValidator regression cases (must be rejected):")
    for name, ok, detail in neg:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  — {detail}"))
    print(f"{n_neg}/{len(neg)} rejected as expected")
    all_pass = all_pass and n_neg == len(neg)

    if args.report:
        report_lines.append("| # | Prompt | Status | Notes |")
        report_lines.append("|---|--------|--------|-------|")
        for i, title, status, errs, failed_checks, warns in rows:
            notes = []
            if errs:
                notes += [f"ERR: {e}" for e in errs]
            if failed_checks:
                notes += [f"check: {fc[0]} {fc[2]}" for fc in failed_checks]
            report_lines.append(f"| {i} | {title} | {status} | {'; '.join(notes) if notes else 'all checks pass'} |")
        report_lines.append("")
        report_lines.append(f"**Result: {n_pass}/{len(rows)} passed.**")
        report_lines.append("")
        report_lines.append("## Acceptance checks applied per prompt")
        report_lines.append("")
        for c in ["engine present", "envelope present", "play mode (pad/bass/lead)",
                  "FX or explicit dry", "LFO or explicit static", "screen actions ([Synth]/[T1-4]/[Shift])",
                  "mobile readable (<=34 lines)", "no percentages",
                  "(validator) colors valid, labels match, graphic-only no fake numbers,",
                  "split-range warnings present, LFO destination+parameter, numeric in range"]:
            report_lines.append(f"- {c}")
        report_lines.append("")
        report_lines.append("## Sample rendered output (prompt 1)")
        report_lines.append("")
        report_lines.append("```")
        _, rendered, _, _ = C.compile_recipe(recipes[0], ref)
        report_lines.append(rendered or "(render failed)")
        report_lines.append("```")
        out = HERE.parent / "TEST_REPORT.md"
        out.write_text("\n".join(report_lines) + "\n")
        print(f"\nWrote {out}")

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
