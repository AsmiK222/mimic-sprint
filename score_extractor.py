#!/usr/bin/env python
"""
Score the current extractor against your hand-annotated gold.jsonl. Credentialed infra.

    python score_extractor.py

Runs the full section -> extract pipeline on the SAME records you annotated, compares
to gold.jsonl, and prints precision/recall for sound type, location, and negation
separately (brief §5 must-have #2). Everything stays local — reads discharge.csv.gz
and gold.jsonl, prints only aggregate metrics. Paste ME just the printed table
(numbers, no patient data) and it becomes the real accuracy baseline for the extractor.
"""
from __future__ import annotations
import sys, os, gzip, csv, argparse

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if not os.path.isdir(_SRC):
    sys.exit("ERROR: run from inside the treble_respire folder (src/ not found).")
sys.path.insert(0, _SRC)

from evaluate import load_gold, score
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


def main():
    if not os.path.exists(GOLD):
        sys.exit(f"ERROR: {GOLD} not found. Run annotate.py first.")
    disc = _find(DISCHARGE)
    if not disc:
        sys.exit(f"ERROR: {DISCHARGE} not found under {MIMIC_DIR}.")

    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="score the Llama extractor instead of rule-based")
    ap.add_argument("--gold", default=GOLD, help="gold file (default gold.jsonl)")
    args = ap.parse_args()

    if args.llm:
        from extract_llm import extract_findings_llm, ollama_available, warm_up
        if not ollama_available():
            sys.exit("ERROR: Ollama not reachable at localhost:11434 (needed for --llm).")
        warm_up()
        extractor = lambda **kw: extract_findings_llm(**kw)
        label = "LLAMA"
    else:
        extractor = lambda **kw: extract_findings(kw.pop("chest_text"), **kw)
        label = "rule-based backstop"

    gold = load_gold(args.gold)
    wanted = set(gold)
    print(f"scoring {label} extractor on {len(wanted)} records from {args.gold}...\n")

    pred: dict[str, list] = {h: [] for h in wanted}
    seen = set()
    op = gzip.open if disc.endswith(".gz") else open
    with op(disc, "rt", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            h = row.get("hadm_id")
            if h in wanted and h not in seen:
                seen.add(h)
                adm = get_admission_exam(row.get("text", "") or "")
                chest = get_chest_text(adm) if adm else None
                if chest:
                    disease = gold[h][0].get("disease_category", "unknown")
                    for f in extractor(chest_text=chest, hadm_id=h,
                                       subject_id=row.get("subject_id", ""),
                                       disease_category=disease,
                                       source_section="admission_exam"):
                        pred[h].append(f.as_dict())
            if len(seen) >= len(wanted):
                break

    missing = wanted - seen
    if missing:
        print(f"NOTE: {len(missing)} annotated records not found in discharge file "
              f"(id mismatch?) — scored as all-misses.\n")

    rep = score(gold, pred)
    print("=" * 58)
    print(f"EXTRACTOR vs GOLD  ({label})")
    print("=" * 58)
    print(rep.render())
    print("=" * 58)

    # multi-finding sentences reported separately (brief must-have #2):
    # restrict to records whose gold has >=2 findings.
    mf_gold = {h: v for h, v in gold.items() if len(v) >= 2}
    mf_pred = {h: pred.get(h, []) for h in mf_gold}
    if mf_gold:
        mf = score(mf_gold, mf_pred)
        print(f"MULTI-FINDING records only (>=2 gold findings, n={len(mf_gold)})")
        print("-" * 58)
        print(mf.render())
        print("=" * 58)

    g = sum(len(v) for v in gold.values())
    p = sum(len(v) for v in pred.values())
    print(f"gold findings: {g}   predicted findings: {p}   records: {len(wanted)}")
    print("\nPaste this table back to set the extractor baseline. Sub-80% sound-type")
    print("precision is expected for the rule-based backstop and is exactly what the")
    print("Llama extractor is built to improve.")


if __name__ == "__main__":
    main()
