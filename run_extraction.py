#!/usr/bin/env python
"""
Run Llama extraction across the powered cohorts and write findings.jsonl.
Credentialed infra. Resumable: re-running skips records already extracted.

    python run_extraction.py --per-disease 500
    python run_extraction.py --per-disease 150 --diseases pneumonia,chf_pulm_oedema

For each sampled admission: locate the admission exam (sections), isolate chest text,
template-flag it, run the Llama extractor, attach the severity stratum, and append the
findings to findings.jsonl. Records with no admission exam / no chest text are recorded
(as extractable=false) so extraction-rate stats are honest.

Severity: ICU/ward fallback from icustays (APACHE II is not native to MIMIC-IV, see
DECISION_LOG D12). SpO2 supplement not wired here (needs MIMIC-IV-ED join) — stratum is
low (ward) / high (ICU) / unknown.
"""
from __future__ import annotations
import sys, os, gzip, csv, json, random, argparse, time

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if not os.path.isdir(_SRC):
    sys.exit("ERROR: run from inside treble_respire (src/ not found).")
sys.path.insert(0, _SRC)

from sections import get_admission_exam, get_chest_text
from templates import flag_admission_exam
from severity import severity_stratum
from extract_llm import extract_findings_llm, ollama_available, warm_up

MIMIC_DIR = r"D:\mimic_data"
DISCHARGE = "discharge.csv.gz"
COHORT_CSV = "cohort.csv"
EVAL_CSV = "eval_set_100.csv"
ICUSTAYS = "icustays.csv.gz"
OUT = "findings.jsonl"
META = "extraction_meta.jsonl"     # one row per record: extractable / template / stratum
POWERED = ["chf_pulm_oedema", "pneumonia", "asthma_exacerbation",
           "copd_exacerbation", "acute_bronchitis"]
SEED = 20250601


def _find(name):
    for root, _d, files in os.walk(MIMIC_DIR):
        if name in files:
            return os.path.join(root, name)
    return None


def _ids(path, col):
    with open(path, newline="") as fh:
        return {r[col]: r for r in csv.DictReader(fh)}


def _icu_hadms(path):
    """Set of hadm_ids that had an ICU stay -> severity 'high' fallback."""
    s = set()
    if not path:
        return s
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt", encoding="utf-8", errors="replace") as fh:
        for r in csv.DictReader(fh):
            if r.get("hadm_id"):
                s.add(r["hadm_id"])
    return s


def _done(path):
    d = set()
    if os.path.exists(path):
        with open(path) as fh:
            for line in fh:
                if line.strip():
                    d.add(json.loads(line)["hadm_id"])
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-disease", type=int, default=500)
    ap.add_argument("--diseases", default=",".join(POWERED),
                    help="comma-separated cohorts to extract")
    args = ap.parse_args()
    diseases = [d.strip() for d in args.diseases.split(",") if d.strip()]

    if not ollama_available():
        sys.exit("ERROR: Ollama not reachable at localhost:11434.")
    disc = _find(DISCHARGE)
    if not disc:
        sys.exit(f"ERROR: {DISCHARGE} not found under {MIMIC_DIR}")
    cohort = _ids(COHORT_CSV, "hadm_id")
    eval_ids = set(_ids(EVAL_CSV, "hadm_id"))
    icu = _icu_hadms(_find(ICUSTAYS))

    # stratified sample per cohort, excluding eval set; deterministic
    sample: dict[str, str] = {}   # hadm_id -> disease
    for disease in diseases:
        pool = [h for h, r in cohort.items()
                if r.get("disease_category") == disease
                and not r.get("excluded_reason") and h not in eval_ids]
        random.Random(SEED).shuffle(pool)
        for h in pool[:args.per_disease]:
            sample[h] = disease
    already = _done(OUT) | _done(META)
    todo = {h: d for h, d in sample.items() if h not in already}
    print(f"cohorts: {diseases}")
    print(f"sampled {len(sample)} records; {len(already)} already done; {len(todo)} to extract\n")
    if not todo:
        print("nothing to do — findings.jsonl already complete for this sample.")
        return

    warm_up()
    out_fh = open(OUT, "a", encoding="utf-8")
    meta_fh = open(META, "a", encoding="utf-8")

    n = 0
    t0 = time.time()
    op = gzip.open if disc.endswith(".gz") else open
    with op(disc, "rt", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            h = row.get("hadm_id")
            if h not in todo:
                continue
            disease = todo[h]
            stratum = severity_stratum(icu=(h in icu))     # ward/ICU fallback
            adm = get_admission_exam(row.get("text", "") or "")
            chest = get_chest_text(adm) if adm else None
            meta = {"hadm_id": h, "disease_category": disease, "severity": stratum,
                    "has_admission_exam": adm is not None,
                    "has_chest_text": bool(chest and chest.strip()),
                    "template_excluded": False}
            if chest and chest.strip():
                # thin-PE check uses the FULL exam section word count (brief's '<20 words'
                # signal), NOT the naturally-short chest line; CTAB check uses chest text.
                flag = flag_admission_exam(chest, other_note_bodies=None)
                thin = len((adm.body or "").split()) < 20
                excluded = flag.ctab_in_severe or flag.forward_copied or thin
                meta["template_excluded"] = excluded
                conf = "template_excluded" if excluded else None
                try:
                    fs = extract_findings_llm(chest, hadm_id=h,
                                              subject_id=row.get("subject_id", ""),
                                              disease_category=disease,
                                              source_section="admission_exam")
                except Exception as e:
                    meta["error"] = str(e)[:120]
                    fs = []
                for f in fs:
                    d = f.as_dict()
                    d["severity"] = stratum
                    if conf:
                        d["confidence"] = "template_excluded"
                    out_fh.write(json.dumps(d) + "\n")
            meta_fh.write(json.dumps(meta) + "\n")
            out_fh.flush(); meta_fh.flush()
            n += 1
            if n % 25 == 0:
                rate = n / (time.time() - t0)
                eta = (len(todo) - n) / rate / 60 if rate else 0
                print(f"  {n}/{len(todo)}  ({rate:.1f} rec/s, ~{eta:.0f} min left)")
            if n >= len(todo):
                break

    out_fh.close(); meta_fh.close()
    print(f"\ndone. {n} records extracted -> {OUT} (findings) + {META} (per-record meta)")
    print("Next:  python build_deliverable.py")


if __name__ == "__main__":
    main()
