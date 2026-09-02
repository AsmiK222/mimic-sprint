"""
Shared 100-record held-out evaluation set (brief Section 2.3).

Stratified random sample, ~15 records per disease category, FIXED seed, drawn from
the full cohort AFTER ICD extraction but BEFORE anyone reads note content — so it is
unbiased and identical across all three tracks. Freeze the hadm_id list to disk and
do not touch those notes except for scoring.
"""
from __future__ import annotations
import pandas as pd

DEFAULT_SEED = 20250601
DEFAULT_PER_DISEASE = 15


def draw_eval_set(cohort_included: pd.DataFrame,
                  per_disease: int = DEFAULT_PER_DISEASE,
                  seed: int = DEFAULT_SEED) -> pd.DataFrame:
    """Return the frozen eval set (hadm_id, subject_id, disease_category).
    Takes min(per_disease, available) per stratum; reproducible for a given seed."""
    parts = []
    for disease, g in cohort_included.groupby("disease_category"):
        n = min(per_disease, len(g))
        parts.append(g.sample(n=n, random_state=seed))
    ev = pd.concat(parts).sort_values(["disease_category", "hadm_id"]).reset_index(drop=True)
    return ev[["hadm_id", "subject_id", "disease_category"]]


def freeze(eval_set: pd.DataFrame, path: str = "eval_set_100.csv") -> None:
    eval_set.to_csv(path, index=False)
    counts = eval_set["disease_category"].value_counts().to_dict()
    print(f"[eval_set] froze {len(eval_set)} records to {path}: {counts}")
