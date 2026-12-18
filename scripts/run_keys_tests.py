#!/usr/bin/env python3
"""
run_keys_tests.py — acceptance suite for the OP-1 harmony guide pipeline.

Covers:
  1. Theory engine: diatonic quality tables vs derived interval math (all modes)
  2. Chord spelling: roman numerals, accidentals (bVI convention), harmonic minor
  3. Letter-based spelling: key signatures, enharmonic roots, numeral case
  4. Validator: rejects bad root/scale/roman
  5. Taxonomy: every vibe validates + spells without exceptions
  6. Intent parser: alias resolution battery
  7. Render: every taxonomy vibe renders a non-trivial PNG

Usage: python3 scripts/run_keys_tests.py
"""
import sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import op1_keys as K
import op1_vibe_intent as V

results = []

def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

# ---- 1. Quality tables vs derived math ---------------------------------
def derived_quality(scale_pcs, deg):
    n = len(scale_pcs)
    r = scale_pcs[(deg - 1) % n]
    third = scale_pcs[(deg + 1) % n]
    fifth = scale_pcs[(deg + 3) % n]
    t3, t5 = (third - r) % 12, (fifth - r) % 12
    if t3 == 4 and t5 == 7: return "maj"
    if t3 == 3 and t5 == 7: return "min"
    if t3 == 3 and t5 == 6: return "dim"
    if t3 == 4 and t5 == 8: return "aug"
    return f"?{t3},{t5}"

for mode in ["major", "dorian", "phrygian", "lydian", "mixolydian", "aeolian", "locrian", "harmonic_minor"]:
    pcs = K.spell_scale("C", mode)
    derived = [derived_quality(pcs, d) for d in range(1, 8)]
    check(f"quality_table:{mode}", derived == K.QUALITY[mode],
          f"derived={derived}" if derived != K.QUALITY[mode] else "")

# ---- 2. Chord spelling battery ------------------------------------------
def spell(root_name, scale, tok):
    """Spell a chord exactly as render_guide does (letter-based, practical root)."""
    root_name = K.practical_root(root_name, scale)
    root = K.FLAT_TO_SHARP.get(root_name, root_name)
    pcs = K.spell_scale(root, scale)
    deg, acc, q = K.parse_roman(tok)
    return K.chord_for_root_degree(K.N2I[root], pcs, scale, deg, acc, q, False,
                                   root_name=root_name)[2]

SPELL_CASES = [
    ("C", "major", "vii", "Bdim"), ("A", "aeolian", "ii", "Bdim"),
    ("A", "aeolian", "bVI", "F"), ("A", "aeolian", "bVII", "G"),
    ("A", "aeolian", "bIII", "C"), ("D", "harmonic_minor", "vii", "C#dim"),
    ("D", "harmonic_minor", "V", "A"), ("D", "harmonic_minor", "III", "Faug"),
    ("A", "dorian", "i", "Am"), ("A", "dorian", "v", "Em"),
    ("A", "dorian", "VII", "G"), ("A", "dorian", "IV", "D"),
    ("E", "phrygian", "II", "F"), ("G", "mixolydian", "VII", "F"),
    ("Bb", "major", "I", "Bb"), ("Eb", "major", "IV", "Ab"),
    ("C", "major_pentatonic", "IV", "F"), ("A", "minor_pentatonic", "VII", "G"),
    ("F", "lydian", "II", "G"), ("C", "lydian", "II", "D"),
    # numeral case vs scale table: agreeing case keeps the table quality...
    ("C", "major", "vii", "Bdim"), ("D", "harmonic_minor", "III", "Faug"),
    # ...disagreeing case is a borrowed chord and the numeral wins
    ("A", "aeolian", "V", "E"), ("F", "lydian", "ii", "Gm"),
    ("C", "major", "iv", "Fm"), ("A", "aeolian", "IV", "D"),
    # chromatic roots spelled by letter
    ("C", "major", "bVII", "Bb"), ("C", "major", "bVI", "Ab"),
    ("C", "major", "#ivdim", "F#dim"), ("B", "locrian", "bII", "C"),
    ("G", "dorian", "bVII", "F"), ("D", "aeolian", "bVI", "Bb"),
    # flat-side modes spell with flats; harmonic minor mixes correctly
    ("G", "dorian", "III", "Bb"), ("D", "phrygian", "II", "Eb"),
    ("D", "harmonic_minor", "VI", "Bb"),
    # theoretical keys move to their practical enharmonic twin
    ("A#", "major", "IV", "Eb"), ("C#", "major", "V", "Ab"),
]
for root, scale, tok, exp in SPELL_CASES:
    got = spell(root, scale, tok)
    check(f"spell:{root}_{scale}_{tok}", got == exp, f"got {got}, want {exp}")

# ---- 2b. Scale strip spelling (what the card prints) --------------------
SCALE_NAME_CASES = [
    ("G", "dorian", ["G", "A", "Bb", "C", "D", "E", "F"]),
    ("C", "dorian", ["C", "D", "Eb", "F", "G", "A", "Bb"]),
    ("D", "phrygian", ["D", "Eb", "F", "G", "A", "Bb", "C"]),
    ("D", "harmonic_minor", ["D", "E", "F", "G", "A", "Bb", "C#"]),
    ("A", "dorian", ["A", "B", "C", "D", "E", "F#", "G"]),
    ("F#", "major", ["F#", "G#", "A#", "B", "C#", "D#", "E#"]),
    ("Bb", "major", ["Bb", "C", "D", "Eb", "F", "G", "A"]),
    ("A#", "major", ["Bb", "C", "D", "Eb", "F", "G", "A"]),
    ("Eb", "major_pentatonic", ["Eb", "F", "G", "Bb", "C"]),
    ("A", "minor_pentatonic", ["A", "C", "D", "E", "G"]),
]
for root, scale, exp in SCALE_NAME_CASES:
    got = K.spell_scale_names(K.practical_root(root, scale), scale)
    check(f"scale_names:{root}_{scale}", got == exp, f"got {got}, want {exp}")

# ---- 3. Validator --------------------------------------------------------
bad_objs = [
    ({"vibe": "x", "root": "H", "scale": "dorian", "progression": ["i"]}, "root"),
    ({"vibe": "x", "root": "D", "scale": "blorp", "progression": ["i"]}, "scale"),
    ({"vibe": "x", "root": "D", "scale": "dorian", "progression": ["VIII"]}, "roman"),
    ({"vibe": "", "root": "D", "scale": "dorian", "progression": ["i"]}, "vibe"),
]
for obj, what in bad_objs:
    check(f"validator_rejects:{what}", len(K.validate(obj)) > 0)

# ---- 4-5. Taxonomy integrity + render ------------------------------------
tax = V.load_taxonomy()
# >= so contributors can add vibes without editing this test.
check("taxonomy_count", len(tax["vibes"]) >= 20, f"got {len(tax['vibes'])}")

# Every taxonomy chord's spelled quality must agree with its numeral's case
# (lowercase = minor/dim, uppercase = major/aug), so a card never prints
# "ii" over a major chord or "V" over a minor one.
for vid, entry in tax["vibes"].items():
    sp = entry["spec"]
    root = K.FLAT_TO_SHARP.get(sp["root"], sp["root"])
    sk = sp["scale"].lower().replace(" ", "_")
    if root not in K.N2I or sk not in K.SCALES:
        continue  # tax_valid below reports it
    pcs = K.spell_scale(root, sk)
    bad = []
    for tok in sp["progression"]:
        deg, acc, q = K.parse_roman(tok)
        qual = K.chord_for_root_degree(K.N2I[root], pcs, sk, deg, acc, q, False)[1]
        core = tok.lstrip("b#♭♯")
        for suf in ("dim", "aug", "m"):
            if core.lower().endswith(suf):
                core = core[: -len(suf)]
                break
        if (qual in ("maj", "aug")) != core.isupper():
            bad.append(f"{tok}->{qual}")
    check(f"tax_numeral_case:{vid}", not bad, ", ".join(bad))

    # Chords written without an accidental must stay in the vibe's scale, or the
    # card's harmony contradicts its own mode (e.g. "ii" in Lydian spells Gm,
    # whose Bb is not in F Lydian). Exception: the raised 7th of natural minor
    # (the harmonic-minor V / vii), a standard minor-key move.
    allowed = set(pcs) if len(pcs) == 7 else set(K.spell_scale(root, K.PENT_PARENT[sk]))
    if sk in ("aeolian", "natural_minor"):
        allowed.add((K.N2I[root] + 11) % 12)
    out_of_scale = []
    for tok in sp["progression"]:
        deg, acc, q = K.parse_roman(tok)
        if acc:
            continue
        tones = K.chord_for_root_degree(K.N2I[root], pcs, sk, deg, acc, q, False)[3]
        if not tones <= allowed:
            out_of_scale.append(tok)
    check(f"tax_in_scale:{vid}", not out_of_scale, f"out of {sk}: {out_of_scale}")

with tempfile.TemporaryDirectory() as td:
    for vid, entry in tax["vibes"].items():
        obj = V.spec_for(vid, tax)
        errs = K.validate(obj)
        if errs:
            check(f"tax_valid:{vid}", False, str(errs))
            continue
        try:
            out = Path(td) / f"{vid}.png"
            K.render_guide(obj, str(out))
            ok = out.exists() and out.stat().st_size > 10_000
            check(f"tax_render:{vid}", ok, f"size={out.stat().st_size if out.exists() else 0}")
        except Exception as e:
            check(f"tax_render:{vid}", False, str(e))

# ---- 6. Intent battery ----------------------------------------------------
INTENT_CASES = [
    ("melancholy but hopeful", "melancholy_but_hopeful"),
    ("like the end of a movie", "melancholy_but_hopeful"),
    ("creepy and unsettling", "eerie_unstable"),
    ("swashbuckling pirate adventure", "swashbuckling"),
    ("sad", "pure_melancholy"),
    ("triumphant victory anthem", "triumphant"),
    ("dreamy floating wonder", "dreamy_wonder"),
    ("the simpsons", "whimsical_comedic"),
    ("menacing villain theme", "menacing"),
    ("smooth late night jazz", "jazzy_resolve"),
    ("sweet home alabama", "bluesy_cool"),
    ("campfire folk song", "rootsy_open"),
    ("happy sunny morning", "bright_open"),
    ("flamenco desert vibes", "exotic_tension"),
    ("heart of courage", "courageous"),
    ("graduation song", "nostalgic_anthem"),
    ("gladiator sacrifice", "noble_tragedy"),
    ("dark knight brooding", "dark_dramatic"),
    ("scarborough fair", "wistful_folk"),
    ("cathedral mystery", "mystical_unease"),
    ("xqzplth nothing matches", None),
    # punctuation/word boundaries survive normalization
    ("Melancholy, but hopeful!", "melancholy_but_hopeful"),
    # multi-word fuzzy queries (used to be glued into one token and never match)
    ("really sad", "pure_melancholy"),
    ("sad and lonely", "pure_melancholy"),
    # a vibe covering the whole query beats a partial alias hit
    ("hopeful melancholy", "melancholy_but_hopeful"),
]
check("norm_keeps_word_spaces", V._norm("Sad,  lonely-ish!") == "sad lonely-ish",
      repr(V._norm("Sad,  lonely-ish!")))
check("substring_whole_words_only", V.resolve("wonderful")[1] != "substring",
      str(V.resolve("wonderful")))

for text, exp in INTENT_CASES:
    vid, kind, score = V.resolve(text)
    check(f"intent:{text[:30]}", vid == exp, f"got {vid}")

# ---- report ---------------------------------------------------------------
fails = [r for r in results if not r[1]]
print(f"\n{len(results) - len(fails)}/{len(results)} passed")
if fails:
    print("\nFAILURES:")
    for name, _, detail in fails:
        print(f"  ✗ {name}  {detail}")
    sys.exit(1)
print("ALL GREEN")
