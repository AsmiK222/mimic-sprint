"""
Hand-labelled dev harness for negation, conjunction scope, double negation, and
temporal/atelectatic qualification (brief Parsing Challenge 3 & 4).

IMPORTANT (decision log): these sentences are hand-written for regression testing
of the negation/qualifier LOGIC. They are NOT a substitute for the shared
100-record held-out evaluation on REAL MIMIC notes — the brief forbids reporting
precision/recall on fabricated text. Real P/R comes post-credentialing.

Each case lists the sound_types we expect and, for each, expected (present, conf).
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from extract import extract_findings

# (sentence, {sound_type: (present, confidence_or_None_to_skip)})
CASES = [
    # --- simple negation ---
    ("No wheezes.", {"wheeze": (False, None)}),
    ("Crackles present at the right base.", {"coarse_crackle": None, "crackle": (True, None)}),
    ("Denies wheezing.", {"wheeze": (False, None)}),
    ("Lungs with no rhonchi.", {"rhonchi": (False, None)}),
    ("Negative for stridor.", {"stridor": (False, None)}),
    ("No crackles appreciated.", {"crackle": (False, None)}),
    # --- conjunction scope (both must negate) ---
    ("No crackles or wheezes.", {"crackle": (False, None), "wheeze": (False, None)}),
    ("No wheezes, rhonchi, or crackles.",
     {"wheeze": (False, None), "rhonchi": (False, None), "crackle": (False, None)}),
    ("No crackles and no wheezes.", {"crackle": (False, None), "wheeze": (False, None)}),
    # --- negation must STOP at clause break (positive finding survives) ---
    ("Crackles at the left base with no wheezes.",
     {"crackle": (True, None), "wheeze": (False, None)}),
    ("Wheezes throughout; no crackles.", {"wheeze": (True, None), "crackle": (False, None)}),
    # --- double negation -> positive but hedged ---
    ("Not without crackles.", {"crackle": (True, "uncertain")}),
    # --- temporal qualification -> uncertain ---
    ("Previously noted crackles.", {"crackle": (None, "uncertain")}),
    ("Resolving crackles at the bases.", {"crackle": (None, "uncertain")}),
    ("Improving wheeze noted.", {"wheeze": (None, "uncertain")}),
    # --- atelectatic / positional -> uncertain (excluded from disease numerators) ---
    ("Fine crackles at bilateral bases, likely atelectatic.",
     {"fine_crackle": (None, "uncertain")}),
    ("Positional crackles that clear with cough.", {"crackle": (None, "uncertain")}),
    # --- multi-finding present ---
    ("Coarse crackles at the right base and expiratory wheezes bilaterally.",
     {"coarse_crackle": (True, None), "wheeze": (True, None)}),
    ("Decreased breath sounds at the left base.", {"diminished": (True, None)}),
    ("Bronchial breathing at the right upper lobe.", {"bronchial": (True, None)}),
    # --- clear template line ---
    ("Lungs clear to auscultation bilaterally.", {"clear": (True, None)}),
    ("Diffuse expiratory wheezes throughout all lung fields. No crackles.",
     {"wheeze": (True, None), "crackle": (False, None)}),
]


def run():
    total = passed = 0
    failures = []
    for text, expect in CASES:
        fs = {f.sound_type: f for f in extract_findings(text)}
        for st, exp in expect.items():
            if exp is None:      # "may or may not appear"; skip strict check
                continue
            total += 1
            want_present, want_conf = exp
            ok = st in fs
            if ok and want_present is not None:
                ok = ok and (fs[st].present is want_present)
            if ok and want_conf is not None:
                ok = ok and (fs[st].confidence == want_conf)
            if ok:
                passed += 1
            else:
                got = fs.get(st)
                failures.append((text, st, exp,
                                 None if got is None else (got.present, got.confidence)))
    print(f"Negation/qualifier dev set: {passed}/{total} checks pass "
          f"({100*passed/total:.0f}%)")
    for text, st, exp, got in failures:
        print(f"  FAIL [{st}] want={exp} got={got}  :: {text}")
    return passed, total


if __name__ == "__main__":
    run()
