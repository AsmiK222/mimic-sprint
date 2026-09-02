#!/usr/bin/env python
"""
Export blind-annotation records to a CSV you fill in Excel (no terminal typing).
Credentialed infra.

    python annotate_export.py --n 12

Writes annotate_sheet.csv with columns:
  hadm_id, disease, chest_text, findings(YOU FILL)
Records with no admission exam / no chest text are skipped automatically (nothing to
annotate). Excludes the eval set and anything already in gold_blind.jsonl.

HOW TO FILL 'findings' (one cell per row): read chest_text, write findings separated
by ';' in the form  sound|zone|present|conf
  present = y or n ;  conf = high or uncertain (default high if omitted)
Examples:
  crackle|Z07/Z08/Z15/Z16|y ; wheeze|unknown|n ; rhonchi|unknown|n
  clear|bilateral|y
  diminished|Z08/Z16|y ; clear|Z07/Z15|y
Leave 'findings' blank ONLY if the exam truly has no lung finding.

Then run:  python annotate_import.py   (converts the sheet -> gold_blind.jsonl)
"""
from __future__ import annotations
import sys, os, gzip, csv, random, argparse

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if not os.path.isdir(_SRC):
    sys.exit("ERROR: run from inside treble_respire (src/ not found).")
sys.path.insert(0, _SRC)

from sections import get_admission_exam, get_chest_text

MIMIC_DIR = r"D:\mimic_data"
DISCHARGE = "discharge.csv.gz"
COHORT_CSV = "cohort.csv"
EVAL_CSV = "eval_set_100.csv"
GOLD = "gold_blind.jsonl"
SHEET = "annotate_sheet.csv"
SEED = 20250601


def _find(name):
    for root, _d, files in os.walk(MIMIC_DIR):
        if name in files:
            return os.path.join(root, name)
    return None


def _ids(path, col):
    if not os.path.exists(path):
        return {}
    with open(path, newline="") as fh:
        return {r[col]: r for r in csv.DictReader(fh)}


def _done():
    import json
    d = set()
    if os.path.exists(GOLD):
        with open(GOLD) as fh:
            for line in fh:
                if line.strip():
                    d.add(json.loads(line)["hadm_id"])
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=12, help="records with a real exam to export")
    ap.add_argument("--eval", action="store_true",
                    help="annotate the SHARED 100-record eval set (brief's benchmark) instead of the training pool")
    ap.add_argument("--out", default=None, help="output CSV (default annotate_sheet.csv)")
    args = ap.parse_args()
    global SHEET
    if args.out:
        SHEET = args.out
    elif args.eval:
        SHEET = "annotate_eval_sheet.csv"

    disc = _find(DISCHARGE)
    if not disc:
        sys.exit(f"ERROR: {DISCHARGE} not found under {MIMIC_DIR}")
    cohort = _ids(COHORT_CSV, "hadm_id")
    if not cohort:
        sys.exit(f"ERROR: {COHORT_CSV} not found. Run run_cohort.py first.")
    eval_ids = set(_ids(EVAL_CSV, "hadm_id"))
    done = _done()

    if args.eval:
        # annotate the shared held-out set itself — the brief's designated benchmark
        pool = [h for h in eval_ids if h in cohort and h not in done]
        print("MODE: annotating the SHARED 100-record eval set (brief benchmark).")
    else:
        pool = [h for h, r in cohort.items()
                if not r.get("excluded_reason") and h not in eval_ids and h not in done]
    random.Random(SEED).shuffle(pool)
    wanted = set(pool[: args.n * 4])
    disease_of = {h: cohort[h]["disease_category"] for h in wanted}

    rows, seen = [], set()
    op = gzip.open if disc.endswith(".gz") else open
    with op(disc, "rt", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            h = row.get("hadm_id")
            if h in wanted and h not in seen:
                seen.add(h)
                adm = get_admission_exam(row.get("text", "") or "")
                chest = get_chest_text(adm) if adm else None
                if chest and chest.strip():
                    rows.append((h, disease_of[h], " ".join(chest.split())))
            if len(rows) >= args.n or len(seen) >= len(wanted):
                if len(rows) >= args.n:
                    break

    with open(SHEET, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["hadm_id", "disease", "chest_text", "findings"])
        for h, d, c in rows:
            w.writerow([h, d, c, ""])

    print(f"wrote {len(rows)} records to {SHEET}")
    print("Open it in Excel, fill the 'findings' column by reading 'chest_text',")
    print("save, then run:  python annotate_import.py")
    print("\nfindings format per cell (';' between findings):  sound|zone|y/n|conf")
    print("  e.g.  crackle|Z07/Z08/Z15/Z16|y ; wheeze|unknown|n")


if __name__ == "__main__":
    main()
