"""
Respiratory disease cohort (brief Component 1).

Include admissions where the respiratory diagnosis is in seq_num 1-3. ICD codes are
reliable ground truth (Skull 2008); exclusions are about acoustic-signal validity.

Design decisions (decision log):
  * OVERLAP RESOLUTION. Several code families overlap. We resolve by an explicit
    priority so each admission gets ONE disease:
      - ICD-9 49322 -> COPD (not asthma-493)      => copd before asthma
      - ICD-9 4661x / ICD-10 J21 -> bronchiolitis  => bronchiolitis before acute_bronchitis
    Within an admission, we assign from the LOWEST seq_num respiratory code (most
    primary), breaking ties by this priority.
  * SQL stays minimal (pull seq<=3 dx + admission_location + note availability);
    assignment + exclusions happen in Python so they are transparent and unit-tested.
  * EXCLUSIONS implemented cleanly: secondary J69 (aspiration) anywhere in the dx list;
    LTCF admission source via admission_location. "Intubated at admission" needs
    ventilation data (not a native column) -> exposed as a pluggable proxy hook,
    flagged, NOT silently faked.
"""
from __future__ import annotations
from typing import Optional, Callable
import pandas as pd

# disease -> (icd10 matchers, icd9 matchers). Matchers are prefix strings; a code
# matches if it startswith any prefix (codes stored without dots, e.g. '49322').
CODES = {
    "copd_exacerbation":  {"icd10": ["J441"],                         "icd9": ["49121", "49122", "49322"]},
    "bronchiolitis":      {"icd10": ["J21"],                          "icd9": ["4661"]},
    "asthma_exacerbation":{"icd10": ["J45", "J46"],                   "icd9": ["493"]},
    "acute_bronchitis":   {"icd10": ["J20", "J22"],                   "icd9": ["4660", "466"]},
    "pneumonia":          {"icd10": ["J10", "J11", "J12", "J13", "J14", "J15", "J16", "J17", "J18"],
                           "icd9": ["480", "481", "482", "483", "484", "485", "486"]},
    "chf_pulm_oedema":    {"icd10": ["I50", "J81"],                   "icd9": ["428", "5184"]},
    "tb":                 {"icd10": ["A15", "A16"],                   "icd9": ["011", "012"]},
}
# priority order for overlap resolution (earlier wins)
PRIORITY = ["copd_exacerbation", "bronchiolitis", "asthma_exacerbation",
            "acute_bronchitis", "pneumonia", "chf_pulm_oedema", "tb"]

# SQL against the standard MIMIC-IV schema. Adjust schema prefixes to your load
# (postgres 'mimiciv_hosp.*' / duckdb table names / BigQuery 'physionet-data...').
COHORT_SQL = """
WITH dx AS (
  -- seq_num is CAST because some loaders (and all_varchar CSV reads) type it as
  -- text; comparing VARCHAR to an integer literal is an error in duckdb/postgres.
  SELECT d.subject_id, d.hadm_id, CAST(d.seq_num AS INTEGER) AS seq_num,
         UPPER(REPLACE(TRIM(d.icd_code), '.', '')) AS icd_code, d.icd_version
  FROM {diagnoses} d
),
adm AS (
  SELECT hadm_id, admission_location FROM {admissions}
),
note AS (  -- at least one discharge summary present
  SELECT DISTINCT hadm_id, TRUE AS has_note FROM {discharge}
)
SELECT dx.subject_id, dx.hadm_id, dx.seq_num, dx.icd_code, dx.icd_version,
       adm.admission_location, COALESCE(note.has_note, FALSE) AS has_note
FROM dx
LEFT JOIN adm  ON adm.hadm_id  = dx.hadm_id
LEFT JOIN note ON note.hadm_id = dx.hadm_id
WHERE dx.seq_num <= 3
"""


def resolve_disease(icd_code: str, icd_version: int) -> Optional[str]:
    """Return the disease for one code (highest PRIORITY family it matches), or None."""
    code = (icd_code or "").replace(".", "").upper()
    key = "icd10" if int(icd_version) == 10 else "icd9"
    for disease in PRIORITY:
        for pref in CODES[disease][key]:
            if code.startswith(pref):
                return disease
    return None


def _has_j69(codes_versions) -> bool:
    return any(int(v) == 10 and c.replace(".", "").upper().startswith("J69")
               for c, v in codes_versions)


def _is_ltcf(admission_location: Optional[str]) -> bool:
    loc = (admission_location or "").upper()
    return "SKILLED NURSING" in loc or "NURSING FACILITY" in loc


def build_cohort(
    dx_rows: pd.DataFrame,
    *,
    intubated_at_admission: Optional[Callable[[str], bool]] = None,
) -> pd.DataFrame:
    """
    dx_rows: output of COHORT_SQL (one row per seq<=3 diagnosis).
    intubated_at_admission: optional callable(hadm_id)->bool wired to your vent data
        (procedureevents / chartevents within ~24h of admittime). If None, that
        exclusion is skipped and reported so the count is honest.
    Returns one row per included admission: hadm_id, subject_id, disease_category,
    plus flags for auditability.
    """
    out = []
    intub_skipped = 0
    for hadm_id, g in dx_rows.groupby("hadm_id"):
        g = g.sort_values("seq_num")
        codes_versions = list(zip(g["icd_code"], g["icd_version"]))

        # assign disease from the lowest-seq respiratory code, priority tiebreak
        assigned = None
        for _, row in g.iterrows():
            d = resolve_disease(row["icd_code"], row["icd_version"])
            if d is not None:
                assigned = d
                break
        if assigned is None:
            continue

        excluded_reason = None
        if not bool(g["has_note"].iloc[0]):
            excluded_reason = "no_discharge_note"
        elif assigned == "pneumonia" and _has_j69(codes_versions):
            excluded_reason = "secondary_J69_aspiration"
        elif assigned == "pneumonia" and _is_ltcf(g["admission_location"].iloc[0]):
            excluded_reason = "LTCF_admission_source"
        elif assigned == "pneumonia" and intubated_at_admission is not None \
                and intubated_at_admission(hadm_id):
            excluded_reason = "intubated_at_admission"

        if assigned == "pneumonia" and intubated_at_admission is None:
            intub_skipped += 1

        out.append({
            "hadm_id": hadm_id,
            "subject_id": g["subject_id"].iloc[0],
            "disease_category": assigned,
            "admission_location": g["admission_location"].iloc[0],
            "excluded_reason": excluded_reason,
        })

    df = pd.DataFrame(out)
    if intub_skipped:
        print(f"[cohort] NOTE: intubated-at-admission exclusion NOT applied to "
              f"{intub_skipped} pneumonia admissions (no vent proxy wired). "
              f"Report this gap or supply intubated_at_admission=.")
    return df


def included(cohort: pd.DataFrame) -> pd.DataFrame:
    return cohort[cohort["excluded_reason"].isna()].reset_index(drop=True)
