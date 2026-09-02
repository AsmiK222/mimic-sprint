#!/usr/bin/env python
"""
Diagnose gold.jsonl completeness vs what the extractor finds. Credentialed infra.

    python diagnose_gold.py

Prints ONLY aggregate counts — no note text, no hadm_ids — so the output is safe to
paste back. Purpose: check whether gold.jsonl is thin (e.g. missing negated findings),
which would make any extractor score badly for the wrong reason.
"""
from __future__ import annotations
import sys, os, gzip, csv
from collections import Counter

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if not os.path.isdir(_SRC):
    sys.exit("ERROR: run from inside treble_respire (src/ not found).")
sys.path.insert(0, _SRC)

from evaluate import load_gold, canon_sound
from sections import get_admission_exam, get_chest_text
from extract import extract_findings

MIMIC_DIR = r"D:\mimic_data"
DISCHARGE = "discharge.csv.gz"
GOLD = "gold.jsonl"


def _find(name):
    for root, _d, files in os.walk(MIMIC_DIR):
        if name in files:
            return os.path.join(root, name)
    return None


def _fmt(counter):
    return ", ".join(f"{k}={v}" for k, v in sorted(counter.items())) or "(none)"


def main():
    gold = load_gold(GOLD)
    disc = _find(DISCHARGE)
    if not disc:
        sys.exit(f"ERROR: {DISCHARGE} not found under {MIMIC_DIR}")

    # gold side
    g_present = g_negated = 0
    g_sound = Counter()
    per_rec = Counter()
    for h, fs in gold.items():
        per_rec[h] = len(fs)
        for f in fs:
            g_sound[canon_sound(f["sound_type"])] += 1
            if f.get("present", True):
                g_present += 1
            else:
                g_negated += 1

    # pred side + chest-text sizes
    wanted = set(gold)
    p_present = p_negated = 0
    p_sound = Counter()
    chest_words = []
    empty_chest = 0
    seen = set()
    op = gzip.open if disc.endswith(".gz") else open
    with op(disc, "rt", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            h = row.get("hadm_id")
            if h in wanted and h not in seen:
                seen.add(h)
                adm = get_admission_exam(row.get("text", "") or "")
                chest = get_chest_text(adm) if adm else None
                if not chest:
                    empty_chest += 1
                    continue
                chest_words.append(len(chest.split()))
                for f in extract_findings(chest, hadm_id=h, subject_id="",
                                          disease_category="x", source_section="admission_exam"):
                    p_sound[canon_sound(f.sound_type)] += 1
                    if f.present:
                        p_present += 1
                    else:
                        p_negated += 1
            if len(seen) >= len(wanted):
                break

    n = len(gold)
    gtot = g_present + g_negated
    ptot = p_present + p_negated
    print("=" * 60)
    print("GOLD COMPLETENESS DIAGNOSTIC")
    print("=" * 60)
    print(f"records annotated          : {n}")
    print(f"gold findings              : {gtot}   ({gtot/n:.1f} per record)")
    print(f"  present / negated        : {g_present} / {g_negated}"
          + ("   <-- NO negated findings in gold!" if g_negated == 0 else ""))
    print(f"  by sound type            : {_fmt(g_sound)}")
    print(f"records with <=1 finding   : {sum(1 for v in per_rec.values() if v <= 1)}/{n}")
    print("-" * 60)
    print(f"extractor findings         : {ptot}   ({ptot/max(1,len(seen)-empty_chest):.1f} per record w/ exam)")
    print(f"  present / negated        : {p_present} / {p_negated}")
    print(f"  by sound type            : {_fmt(p_sound)}")
    if chest_words:
        cw = sorted(chest_words)
        print(f"chest-text words (median)  : {cw[len(cw)//2]}  (min {cw[0]}, max {cw[-1]})")
    print(f"records w/ no admission exam: {empty_chest}")
    print("=" * 60)
    verdict = []
    if g_negated == 0 and p_negated > 0:
        verdict.append("Gold has ZERO negated findings but the notes clearly contain them\n"
                       "  -> gold is under-annotated (negatives skipped). Re-annotate with negatives.")
    if gtot / n < 1.5 and ptot / max(1, len(seen)-empty_chest) > gtot / n + 0.5:
        verdict.append("Gold averages <1.5 findings/record while exams contain more\n"
                       "  -> gold is thin; the extractor is penalised for real findings you didn't log.")
    print("VERDICT: " + ("\n         ".join(verdict) if verdict
                         else "gold density looks reasonable; extractor gap is genuine."))


if __name__ == "__main__":
    main()
