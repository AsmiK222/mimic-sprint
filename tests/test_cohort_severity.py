"""
Cohort / severity / eval-set tests on a SYNTHETIC mini-MIMIC (duckdb).

Rows are fabricated to exercise overlap resolution and every exclusion path. Not real
MIMIC data. Confirms the SQL runs and the Python assignment/exclusion logic is correct
before it ever touches the real database.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import duckdb
import pandas as pd
from cohort import COHORT_SQL, build_cohort, included, resolve_disease
from severity import severity_stratum, spo2_bucket
from eval_set import draw_eval_set


def make_db():
    con = duckdb.connect()
    diagnoses = pd.DataFrame([
        # hadm, seq, code, ver   -- (dots stripped as in MIMIC)
        ("s1", "h1", 1, "J189", 10),   # pneumonia, has note -> INCLUDE
        ("s2", "h2", 2, "486", 9),     # pneumonia primary-ish...
        ("s2", "h2", 1, "5070", 9),    # ...but secondary aspiration pneumonitis? no
        ("s2", "h2", 3, "J690", 10),   # secondary J69 aspiration -> EXCLUDE pneumonia
        ("s3", "h3", 1, "J181", 10),   # pneumonia from SNF -> EXCLUDE (LTCF)
        ("s4", "h4", 1, "J159", 10),   # pneumonia, NO discharge note -> EXCLUDE
        ("s5", "h5", 1, "49322", 9),   # overlaps asthma-493 -> must be COPD
        ("s6", "h6", 1, "49300", 9),   # asthma
        ("s7", "h7", 1, "46611", 9),   # overlaps acute_bronchitis-466 -> bronchiolitis
        ("s8", "h8", 1, "4660", 9),    # acute bronchitis
        ("s9", "h9", 1, "4280", 9),    # CHF
        ("s10", "h10", 1, "011", 9),   # TB
        ("s11", "h11", 1, "J210", 10), # bronchiolitis (ICD-10)
        ("s12", "h12", 1, "I10", 10),  # hypertension only -> NOT in cohort
    ], columns=["subject_id", "hadm_id", "seq_num", "icd_code", "icd_version"])

    admissions = pd.DataFrame([
        ("h1", "EMERGENCY ROOM"), ("h2", "EMERGENCY ROOM"),
        ("h3", "TRANSFER FROM SKILLED NURSING FACILITY"),
        ("h4", "PHYSICIAN REFERRAL"), ("h5", "EMERGENCY ROOM"),
        ("h6", "EMERGENCY ROOM"), ("h7", "EMERGENCY ROOM"),
        ("h8", "EMERGENCY ROOM"), ("h9", "EMERGENCY ROOM"),
        ("h10", "EMERGENCY ROOM"), ("h11", "EMERGENCY ROOM"),
        ("h12", "EMERGENCY ROOM"),
    ], columns=["hadm_id", "admission_location"])

    # every hadm has a note EXCEPT h4
    discharge = pd.DataFrame(
        [(h,) for h in ["h1", "h2", "h3", "h5", "h6", "h7", "h8", "h9", "h10", "h11", "h12"]],
        columns=["hadm_id"])

    con.register("diagnoses_icd", diagnoses)
    con.register("admissions", admissions)
    con.register("discharge", discharge)
    return con


def test_resolver():
    assert resolve_disease("49322", 9) == "copd_exacerbation"     # not asthma
    assert resolve_disease("49300", 9) == "asthma_exacerbation"
    assert resolve_disease("46611", 9) == "bronchiolitis"         # not acute_bronchitis
    assert resolve_disease("4660", 9) == "acute_bronchitis"
    assert resolve_disease("J21", 10) == "bronchiolitis"
    assert resolve_disease("J189", 10) == "pneumonia"
    assert resolve_disease("I10", 10) is None
    print("resolver overlap priority: PASS")


def test_cohort():
    con = make_db()
    sql = COHORT_SQL.format(diagnoses="diagnoses_icd", admissions="admissions", discharge="discharge")
    dx = con.execute(sql).df()
    cohort = build_cohort(dx)  # no intubation proxy -> reported, not faked

    by = {r.hadm_id: r for r in cohort.itertuples()}
    ok = lambda h: pd.isna(by[h].excluded_reason)   # not excluded
    assert by["h1"].disease_category == "pneumonia" and ok("h1")
    assert by["h2"].excluded_reason == "secondary_J69_aspiration"
    assert by["h3"].excluded_reason == "LTCF_admission_source"
    assert by["h4"].excluded_reason == "no_discharge_note"
    assert by["h5"].disease_category == "copd_exacerbation" and ok("h5")
    assert by["h6"].disease_category == "asthma_exacerbation" and ok("h6")
    assert by["h7"].disease_category == "bronchiolitis" and ok("h7")
    assert by["h8"].disease_category == "acute_bronchitis" and ok("h8")
    assert by["h9"].disease_category == "chf_pulm_oedema" and ok("h9")
    assert by["h10"].disease_category == "tb" and ok("h10")
    assert by["h11"].disease_category == "bronchiolitis" and ok("h11")
    assert "h12" not in by  # non-respiratory dropped
    inc = included(cohort)
    assert set(inc["hadm_id"]) == {"h1", "h5", "h6", "h7", "h8", "h9", "h10", "h11"}
    print(f"cohort assignment + exclusions: PASS ({len(inc)} included, "
          f"{len(cohort)-len(inc)} excluded)")


def test_severity():
    assert severity_stratum(apache=8) == "low"
    assert severity_stratum(apache=22) == "high"
    assert severity_stratum(apache=12) == "mid"       # 10-15 band excluded from strata
    assert severity_stratum(icu=True) == "high"
    assert severity_stratum(icu=False) == "low"
    assert spo2_bucket(96) == "lt95"                  # 96-3=93 -> <95
    assert spo2_bucket(98) == "ge95"                  # 98-3=95 -> >=95
    print("severity + SpO2 correction: PASS")


def test_eval_set():
    rows = ([{"hadm_id": f"p{i}", "subject_id": f"s{i}", "disease_category": "pneumonia"} for i in range(20)]
            + [{"hadm_id": f"t{i}", "subject_id": f"s{i}", "disease_category": "tb"} for i in range(5)])
    cohort = pd.DataFrame(rows)
    ev1 = draw_eval_set(cohort, per_disease=15, seed=20250601)
    ev2 = draw_eval_set(cohort, per_disease=15, seed=20250601)
    counts = ev1["disease_category"].value_counts().to_dict()
    assert counts["pneumonia"] == 15 and counts["tb"] == 5    # min(15, available)
    assert list(ev1["hadm_id"]) == list(ev2["hadm_id"])       # reproducible
    print(f"eval-set stratified draw (fixed seed, reproducible): PASS ({len(ev1)} records)")


if __name__ == "__main__":
    test_resolver(); test_cohort(); test_severity(); test_eval_set()
    print("All cohort / severity / eval-set logic tests PASS.")
