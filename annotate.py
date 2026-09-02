#!/usr/bin/env python
"""
Annotation helper for the Day 1-2 manual read (brief §6). Credentialed infra only.

    python annotate.py --n 25

For each sampled admission it:
  * excludes anything in eval_set_100.csv (never annotate the held-out set)
  * runs sections.detect_sections() and shows the DETECTED admission-exam chest text
  * shows what the rule-based extractor found (a starting point you correct, not trust)
  * lets you type the correct findings, which are appended to gold.jsonl in the exact
    schema.Finding shape the scorer consumes
  * logs any header the detector missed to header_misses.log

Nothing here uploads anything; it reads your local discharge.csv.gz and writes two
local files. Send me header_misses.log + a note on negation phrasings afterwards —
that is what the Llama extractor gets built against. Do NOT paste note text into chat.

Commands at the finding prompt:
  <sound> <zone> <present> [conf]   e.g.  crackle Z07/Z15 y high
                                          wheeze bilateral n
  auto            accept all rule-based findings shown above as-is
  skip            no findings for this record (records it as annotated, empty)
  miss <text>     log a header/pattern the detector missed
  done            finish this record and move to the next
  quit            stop (progress is saved as you go)
"""
from __future__ import annotations
import argparse, sys, os, json, gzip, csv, random

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if not os.path.isdir(_SRC):
    sys.exit("ERROR: run this from inside the treble_respire folder (src/ not found).")
sys.path.insert(0, _SRC)

from sections import get_admission_exam, get_chest_text, admission_exam_found
from extract import extract_findings
from schema import Finding, SOUND_TYPES

# --- config (matches run_cohort.py) ---
MIMIC_DIR = r"D:\mimic_data"
DISCHARGE_GLOB = "discharge.csv.gz"
COHORT_CSV = "cohort.csv"
EVAL_CSV = "eval_set_100.csv"
GOLD_OUT = "gold.jsonl"
MISS_LOG = "header_misses.log"
SEED = 20250601


def _find(name):
    for root, _dirs, files in os.walk(MIMIC_DIR):
        if name in files:
            return os.path.join(root, name)
    return None


def _load_ids(path, col):
    if not os.path.exists(path):
        return {}
    with open(path, newline="") as fh:
        return {row[col]: row for row in csv.DictReader(fh)}


def _already_done(path=GOLD_OUT):
    done = set()
    if os.path.exists(path):
        with open(path) as fh:
            for line in fh:
                line = line.strip()
                if line:
                    done.add(json.loads(line).get("hadm_id"))
    return done


def _stream_notes(path, wanted: set, found: dict):
    """Stream discharge.csv.gz, yielding (hadm_id, subject_id, text) for wanted ids."""
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            h = row.get("hadm_id")
            if h in wanted and h not in found:
                found[h] = True
                yield h, row.get("subject_id", ""), row.get("text", "")
            if len(found) >= len(wanted):
                break


def _parse_finding(line, hadm, subj, disease):
    parts = line.split()
    if len(parts) < 3:
        return None, "need: <sound> <zone> <present:y/n> [conf]"
    sound, zone, present = parts[0], parts[1], parts[2].lower()
    conf = parts[3] if len(parts) > 3 else "high"
    if sound not in SOUND_TYPES:
        return None, f"unknown sound '{sound}'. valid: {sorted(SOUND_TYPES)}"
    try:
        f = Finding(hadm_id=hadm, subject_id=subj, disease_category=disease,
                    sound_type=sound, present=present in ("y", "yes", "true", "t"),
                    confidence=conf, source_section="admission_exam", zone=zone)
        return f, None
    except ValueError as e:
        return None, str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=25, help="records to sample")
    ap.add_argument("--blind", action="store_true",
                    help="hide extractor guesses; annotate independently (for a trustworthy score)")
    ap.add_argument("--out", default=None,
                    help="gold file to write (default gold.jsonl; use gold_blind.jsonl for scoring)")
    args = ap.parse_args()
    gold_path = args.out or ("gold_blind.jsonl" if args.blind else GOLD_OUT)

    disc = _find(DISCHARGE_GLOB)
    if not disc:
        sys.exit(f"ERROR: {DISCHARGE_GLOB} not found under {MIMIC_DIR}. Set MIMIC_DIR.")
    cohort = _load_ids(COHORT_CSV, "hadm_id")
    if not cohort:
        sys.exit(f"ERROR: {COHORT_CSV} not found. Run run_cohort.py first.")
    eval_ids = set(_load_ids(EVAL_CSV, "hadm_id"))
    done = _already_done(gold_path)

    # candidate pool: included cohort, NOT in eval set, NOT already annotated
    pool = [h for h, r in cohort.items()
            if not r.get("excluded_reason") and h not in eval_ids and h not in done]
    random.Random(SEED).shuffle(pool)
    wanted = set(pool[:args.n * 3])   # over-sample; some notes may be short/empty
    disease_of = {h: cohort[h]["disease_category"] for h in wanted}

    print(f"sampling up to {args.n} records (excluding {len(eval_ids)} eval + "
          f"{len(done)} already done). streaming {os.path.basename(disc)}...\n")

    gold_fh = open(gold_path, "a", encoding="utf-8")
    miss_fh = open(MISS_LOG, "a", encoding="utf-8")
    annotated = 0
    for hadm, subj, text in _stream_notes(disc, wanted, {}):
        if annotated >= args.n:
            break
        disease = disease_of.get(hadm, "unknown")
        adm = get_admission_exam(text)
        chest = get_chest_text(adm) if adm else None

        print("=" * 72)
        print(f"hadm_id={hadm}  disease={disease}")
        if not adm:
            print("  ** no admission exam detected ** "
                  "(if the note HAS one, use `miss <header text>`)")
        else:
            print(f"  admission section [{adm.confidence}]: {adm.label!r}")
            print(f"  chest text: {chest!r}")
            auto = extract_findings(chest or "", hadm_id=hadm, subject_id=subj,
                                    disease_category=disease, source_section="admission_exam")
            if args.blind:
                print("  [BLIND] type the findings YOU read; guesses hidden for an honest score.")
            else:
                print("  rule-based guesses (correct these):")
                for f in auto:
                    print(f"     {f.sound_type} {f.zone} {'y' if f.present else 'n'} {f.confidence}")
        print("  commands: <sound> <zone> <y/n> [conf] | auto | skip | miss <t> | done | quit")

        recorded = []
        while True:
            try:
                cmd = input("  > ").strip()
            except EOFError:
                cmd = "quit"
            if not cmd:
                continue
            low = cmd.lower()
            if low == "quit":
                gold_fh.close(); miss_fh.close()
                print(f"\nstopped. {annotated} records annotated this session -> {gold_path}")
                return
            if low == "done":
                break
            if low == "skip":
                recorded = []
                break
            if low == "auto" and adm and not args.blind:
                recorded = list(auto); print(f"    accepted {len(auto)} findings"); continue
            if low == "auto" and args.blind:
                print("    (auto disabled in --blind mode: type findings yourself)"); continue
            if low.startswith("miss "):
                miss_fh.write(cmd[5:].strip() + "\n"); miss_fh.flush()
                print("    logged header/pattern miss"); continue
            f, err = _parse_finding(cmd, hadm, subj, disease)
            if err:
                print("    " + err)
            else:
                recorded.append(f); print(f"    + {f.sound_type} {f.zone} "
                                          f"{'present' if f.present else 'negated'}")

        for f in recorded:
            gold_fh.write(json.dumps(f.as_dict()) + "\n")
        gold_fh.flush()
        annotated += 1
        print(f"  saved {len(recorded)} findings ({annotated}/{args.n})")

    gold_fh.close(); miss_fh.close()
    print(f"\ndone. {annotated} records -> {gold_path}; header misses -> {MISS_LOG}")
    print("Send me header_misses.log + notes on real negation phrasings to build the extractor.")


if __name__ == "__main__":
    main()
