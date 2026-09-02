#!/usr/bin/env python3
"""
End-to-end pipeline driver.

    python3 run_pipeline.py --demo     # runs the whole chain on synthetic data
    python3 run_pipeline.py --help

Chain: cohort -> frozen eval draw -> severity -> admission-exam section detect
       -> template flag -> finding extraction -> structured findings.

DEMO mode uses a synthetic mini-MIMIC (no credentials, no MIMIC data) so you can watch
every stage execute today. REAL mode (`run_real`) takes YOUR database connection and
runs on the credentialed box. Two stages are intentionally still stubs until your
Day 1-2 note read: the LLM (Llama) extractor — demo uses the rule-based backstop in
`extract.py` in its place — and the CPT aggregation/validity module.
"""
from __future__ import annotations
import argparse, sys, os
# --- import guard (inline: must work before src/ is on the path) ---
_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if not os.path.isdir(_SRC):
    sys.exit(
        f"\nERROR: can't find the 'src' folder next to this script.\n"
        f"  script is at : {_ROOT}\n"
        f"  expected     : {_SRC}\n\n"
        f"You are running from the wrong directory. This script must sit INSIDE the\n"
        f"treble_respire folder, alongside src/, tests/ and bn/.\n"
        f"Fix:  cd into treble_respire, then re-run.\n"
    )
sys.path.insert(0, _SRC)
from _bootstrap import ensure_src, verify
ensure_src(__file__)


import duckdb
import pandas as pd

import cohort as _cohort
verify(_cohort, "COHORT_SQL", pip_name="cohort")
from cohort import COHORT_SQL, build_cohort, included
from eval_set import draw_eval_set
from severity import severity_stratum
from sections import get_admission_exam, get_chest_text, admission_exam_found
from templates import flag_admission_exam
from extract import extract_findings   # rule-based backstop; Llama slots in here later


# --- synthetic fixtures for --demo (NOT real MIMIC) -------------------------
_DEMO_NOTES = {
    "h1": """History of Present Illness: fever, productive cough.
Physical Exam:
LUNGS: Coarse inspiratory crackles at the right base with dullness to percussion and
increased tactile fremitus over the right lower lobe. Bronchial breath sounds at the
right base. No wheezes.
Pertinent Results: WBC 15.
Discharge Physical Exam:
LUNGS: Clear to auscultation bilaterally.
""",
    "h5": """ADMISSION PHYSICAL EXAM:
CHEST: Diffuse expiratory wheezes throughout all lung fields with a prolonged
expiratory phase and reduced air entry bilaterally. No crackles appreciated.
Brief Hospital Course: nebs.
""",
    "h9": """Physical Examination:
LUNGS: Fine crackles at the bilateral bases extending to the mid zones with dullness
to percussion at the left base and reduced breath sounds at both bases. No wheezes.
Pertinent Results: BNP elevated.
""",
}
_DEMO_SEVERITY = {   # synthetic apache / icu / o2sat
    "h1": dict(apache=8, icu=False, o2sat=94),
    "h5": dict(apache=None, icu=False, o2sat=96),
    "h9": dict(apache=18, icu=True, o2sat=90),
}


def _demo_db():
    con = duckdb.connect()
    con.register("diagnoses_icd", pd.DataFrame([
        ("s1", "h1", 1, "J189", 10), ("s5", "h5", 1, "49322", 9),
        ("s9", "h9", 1, "4280", 9),
    ], columns=["subject_id", "hadm_id", "seq_num", "icd_code", "icd_version"]))
    con.register("admissions", pd.DataFrame(
        [("h1", "EMERGENCY ROOM"), ("h5", "EMERGENCY ROOM"), ("h9", "EMERGENCY ROOM")],
        columns=["hadm_id", "admission_location"]))
    con.register("discharge", pd.DataFrame([("h1",), ("h5",), ("h9",)], columns=["hadm_id"]))
    return con


def run(con, notes: dict, severity_meta: dict, *, per_disease=15, freeze_path=None):
    print("STAGE 1  cohort")
    sql = COHORT_SQL.format(diagnoses="diagnoses_icd", admissions="admissions", discharge="discharge")
    cohort = build_cohort(con.execute(sql).df())
    inc = included(cohort)
    print(inc[["hadm_id", "disease_category"]].to_string(index=False))

    print("\nSTAGE 2  frozen eval draw")
    ev = draw_eval_set(inc, per_disease=per_disease)
    print(f"  eval set: {len(ev)} records "
          f"({ev['disease_category'].value_counts().to_dict()})")
    if freeze_path:
        ev.to_csv(freeze_path, index=False); print(f"  froze -> {freeze_path}")

    print("\nSTAGE 3-6  severity + section + template + extraction")
    all_findings = []
    for r in inc.itertuples():
        note = notes.get(r.hadm_id)
        meta = severity_meta.get(r.hadm_id, {})
        strat = severity_stratum(apache=meta.get("apache"), icu=meta.get("icu"), o2sat=meta.get("o2sat"))
        if not note or not admission_exam_found(note):
            print(f"  {r.hadm_id} [{r.disease_category}] severity={strat}  no admission exam -> skip")
            continue
        adm = get_admission_exam(note)
        chest = get_chest_text(adm) or ""
        flag = flag_admission_exam(chest, apache=meta.get("apache"))
        conf = "template_excluded" if flag.excluded else "high"
        fs = extract_findings(chest, hadm_id=r.hadm_id, subject_id=str(r.subject_id),
                              disease_category=r.disease_category, source_section="admission_exam")
        for f in fs:
            if conf == "template_excluded":
                f.confidence = "template_excluded"
            all_findings.append(f)
        tag = f" [{flag.reason}]" if flag.reason else ""
        print(f"  {r.hadm_id} [{r.disease_category}] severity={strat} "
              f"section={adm.confidence}{tag} -> {len(fs)} findings")
        for f in fs:
            print(f"        {f.sound_type:<14} zone={f.zone:<10} present={f.present!s:<5} conf={f.confidence}")

    print(f"\nDONE. {len(all_findings)} structured findings extracted.")

    print("\nSTAGE 7  CPTs + validity assessment (Section 2.1 format)")
    from cpt import compute_cpt, co_occurrence
    sev_by_hadm = {h: severity_stratum(apache=m.get("apache"), icu=m.get("icu"),
                                       o2sat=m.get("o2sat"))
                   for h, m in severity_meta.items()}
    cohort_counts = inc["disease_category"].value_counts().to_dict()
    for disease in sorted({f.disease_category for f in all_findings}):
        for sound in ("crackle", "wheeze"):
            e = compute_cpt(all_findings, sev_by_hadm, disease=disease,
                            sound_type=sound, n_cohort=cohort_counts.get(disease))
            if e.n_pooled == 0:
                continue
            print("\n" + e.render())
        co = co_occurrence(all_findings, disease=disease)
        if co.n:
            print("\n" + co.render())

    print("\nNEXT (real run): swap the rule-based extractor for Llama; feed the same")
    print("      findings + severity strata into this CPT stage on the full cohort.")
    return all_findings


def run_real(con, notes_by_hadm: dict, severity_by_hadm: dict, freeze_path="eval_set_100.csv"):
    """On credentialed infra: `con` = your duckdb/postgres connection with MIMIC-IV
    loaded; `notes_by_hadm` = hadm_id -> discharge summary text pulled from
    mimiciv_note.discharge; `severity_by_hadm` = hadm_id -> {apache?, icu, o2sat}.
    Adjust the schema names inside COHORT_SQL first."""
    return run(con, notes_by_hadm, severity_by_hadm, per_disease=15, freeze_path=freeze_path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="run the full chain on synthetic data")
    args = ap.parse_args()
    if not args.demo:
        ap.print_help()
        print("\nNo --demo given. Real runs go through run_real(con, notes, severity) on your box.")
        sys.exit(0)
    run(_demo_db(), _DEMO_NOTES, _DEMO_SEVERITY)
