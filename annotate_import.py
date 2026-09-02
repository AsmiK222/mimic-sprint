#!/usr/bin/env python
"""
Convert the filled annotate_sheet.csv into gold_blind.jsonl. Credentialed infra.

    python annotate_import.py

Parses the 'findings' cell you filled (format: sound|zone|y/n|conf, ';'-separated),
validates every finding against the schema, and writes gold_blind.jsonl. Reports any
row it couldn't parse so you can fix that cell and re-run (it overwrites, so it's safe
to run repeatedly).
"""
from __future__ import annotations
import sys, os, csv, json

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if not os.path.isdir(_SRC):
    sys.exit("ERROR: run from inside treble_respire (src/ not found).")
sys.path.insert(0, _SRC)

from schema import Finding, SOUND_TYPES

SHEET = "annotate_sheet.csv"
GOLD = "gold_blind.jsonl"


def parse_cell(cell, hadm, disease):
    """Return (list_of_Finding, list_of_errors)."""
    out, errs = [], []
    cell = (cell or "").strip()
    if not cell:
        return out, errs                       # legitimately no findings
    for chunk in cell.split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = [p.strip() for p in chunk.split("|")]
        if len(parts) < 3:
            errs.append(f"'{chunk}' needs sound|zone|y/n[|conf]")
            continue
        sound, zone, pres = parts[0], parts[1], parts[2].lower()
        conf = parts[3].lower() if len(parts) > 3 else "high"
        if sound not in SOUND_TYPES:
            errs.append(f"'{chunk}': unknown sound '{sound}'")
            continue
        try:
            out.append(Finding(
                hadm_id=hadm, subject_id="", disease_category=disease,
                sound_type=sound, present=pres in ("y", "yes", "true", "t"),
                confidence=conf, source_section="admission_exam", zone=zone))
        except ValueError as e:
            errs.append(f"'{chunk}': {e}")
    return out, errs


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default=None, help="filled CSV to import (default annotate_sheet.csv)")
    ap.add_argument("--out", default=None, help="gold jsonl to write (default gold_blind.jsonl)")
    ap.add_argument("--eval", action="store_true",
                    help="shortcut: import annotate_eval_sheet.csv -> gold_eval.jsonl")
    args = ap.parse_args()
    sheet = args.sheet or ("annotate_eval_sheet.csv" if args.eval else SHEET)
    gold_out = args.out or ("gold_eval.jsonl" if args.eval else GOLD)

    if not os.path.exists(sheet):
        sys.exit(f"ERROR: {sheet} not found. Run annotate_export.py and fill it first.")
    findings, all_errs, n_rows, n_blank = [], [], 0, 0
    with open(sheet, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            n_rows += 1
            fs, errs = parse_cell(row.get("findings"), row["hadm_id"], row.get("disease", "unknown"))
            if not fs and not errs:
                n_blank += 1
            findings.extend(fs)
            for e in errs:
                all_errs.append(f"  row {row['hadm_id']}: {e}")

    if all_errs:
        print("PARSE ERRORS (fix these cells in the CSV and re-run):")
        print("\n".join(all_errs))
        print(f"\n{len(all_errs)} errors — {gold_out} NOT written until clean.")
        sys.exit(1)

    with open(gold_out, "w", encoding="utf-8") as fh:
        for f in findings:
            fh.write(json.dumps(f.as_dict()) + "\n")
    print(f"wrote {len(findings)} findings from {n_rows} rows "
          f"({n_blank} rows had no lung finding) -> {gold_out}")
    print(f"Next:  python score_extractor.py --llm --gold {gold_out}")


if __name__ == "__main__":
    main()
