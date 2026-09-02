#!/usr/bin/env python
"""
Run the cohort + freeze the shared eval set on REAL MIMIC-IV. Credentialed infra only.

    python run_cohort.py --dry-run     # validate connection + table names, touch nothing
    python run_cohort.py               # build cohort, print counts, freeze eval set

EDIT THE CONFIG BLOCK BELOW FIRST. Nothing else should need changing.

-------------------------------------------------------------------------------
DOWNLOADING THE DATA (you need FOUR files, ~1.6 GB total — not the whole dataset)

PhysioNet ships MIMIC-IV as gzipped CSVs. There is NO prebuilt duckdb/postgres
database to download, and you do NOT need to build one: BACKEND="csv" reads the
.csv.gz files directly through duckdb.

From MIMIC-IV v3.1  (https://physionet.org/content/mimiciv/3.1/):
    hosp/diagnoses_icd.csv.gz     ~30 MB
    hosp/admissions.csv.gz        ~10 MB
    icu/icustays.csv.gz           ~ 3 MB
From MIMIC-IV-Note v2.2  (https://physionet.org/content/mimic-iv-note/2.2/):
    note/discharge.csv.gz        ~1.5 GB   <- SEPARATE PhysioNet project; the DUA
                                              must be signed for it too

Easiest on Windows: log in to PhysioNet in the browser and download those four
files. Keep the folder structure or flatten it — MIMIC_DIR is searched recursively.

If you have wget:
    wget --user YOUR_USERNAME --ask-password \
      https://physionet.org/files/mimiciv/3.1/hosp/diagnoses_icd.csv.gz
(and likewise for the other three; note/discharge.csv.gz lives under
 https://physionet.org/files/mimic-iv-note/2.2/note/)

Versions above were current as of this writing — check the PhysioNet page for newer.
Note: discharge.csv.gz is large, so the first run takes a few minutes while duckdb
scans it for the has_note join. That is expected, not a hang.
-------------------------------------------------------------------------------

Order matters (brief §2.3): the eval set is drawn AFTER ICD extraction but BEFORE
anyone reads note content, so it is unbiased. This script does exactly that and writes
`eval_set_100.csv`. Do not open those notes except for scoring.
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


# =============================== CONFIG ====================================
# 1. How to connect. Pick ONE backend.
BACKEND = "csv"             # "csv" | "duckdb" | "postgres" | "parquet"
#   "csv"      <- SIMPLEST: point at the .csv.gz files downloaded from PhysioNet.
#                 No database to install or build. Set MIMIC_DIR below.

MIMIC_DIR = r"D:\mimic-iv"            # BACKEND="csv": folder holding the PhysioNet
                                      #   downloads. Searched RECURSIVELY for the four
                                      #   files, so the physionet.org/files/... folder
                                      #   structure works as-is.
DUCKDB_PATH = "mimic.duckdb"          # BACKEND="duckdb": path to your .duckdb file
POSTGRES_URI = "postgresql://user:pass@localhost:5432/mimiciv"   # BACKEND="postgres"
PARQUET_DIR = r"D:\mimic-iv\parquet"  # BACKEND="parquet": folder with the files below

# 2. Table names as they exist in YOUR load. Common variants shown in comments.
TBL_DIAGNOSES = "mimiciv_hosp.diagnoses_icd"   # or "diagnoses_icd"
TBL_ADMISSIONS = "mimiciv_hosp.admissions"     # or "admissions"
TBL_DISCHARGE = "mimiciv_note.discharge"       # or "discharge"
TBL_ICUSTAYS = "mimiciv_icu.icustays"          # or "icustays"  (severity fallback)

# For BACKEND="parquet", these filenames are used instead of the table names above.
PARQUET_FILES = {
    "diagnoses": "diagnoses_icd.parquet",
    "admissions": "admissions.parquet",
    "discharge": "discharge.parquet",
    "icustays": "icustays.parquet",
}

EVAL_PER_DISEASE = 15
EVAL_OUT = "eval_set_100.csv"
COHORT_OUT = "cohort.csv"
# ===========================================================================

import cohort as _cohort
verify(_cohort, "COHORT_SQL", pip_name="cohort")
from cohort import COHORT_SQL, build_cohort, included
from eval_set import draw_eval_set


# the four files we need (names as PhysioNet ships them)
CSV_FILES = {
    "diagnoses":  "diagnoses_icd",   # mimiciv/3.1/hosp/
    "admissions": "admissions",      # mimiciv/3.1/hosp/
    "discharge":  "discharge",       # mimic-iv-note/2.2/note/   <- separate download
    "icustays":   "icustays",        # mimiciv/3.1/icu/
}


def _find_csv(root: str, stem: str):
    """Locate <stem>.csv.gz (or .csv) anywhere under root."""
    for dirpath, _dirs, files in os.walk(root):
        for ext in (".csv.gz", ".csv"):
            if stem + ext in files:
                return os.path.join(dirpath, stem + ext)
    return None


def connect():
    if BACKEND == "csv":
        import duckdb
        if not os.path.isdir(MIMIC_DIR):
            sys.exit(f"ERROR: MIMIC_DIR not found: {MIMIC_DIR}\n"
                     f"Set MIMIC_DIR to the folder where you downloaded the PhysioNet files.")
        con = duckdb.connect()
        missing = []
        for alias, stem in CSV_FILES.items():
            path = _find_csv(MIMIC_DIR, stem)
            if path is None:
                missing.append(stem)
                continue
            con.execute(f"CREATE VIEW {alias} AS "
                        f"SELECT * FROM read_csv_auto('{path}', all_varchar=True, ignore_errors=true)")  # all_varchar: ICD-9 leading zeros ('011' = TB) must not become integers
            print(f"  found {alias:<11} {path}")
        if missing:
            sys.exit("\nERROR: could not find these files under "
                     f"{MIMIC_DIR}:\n  " + "\n  ".join(s + '.csv.gz' for s in missing) +
                     "\n\nSee the download list at the top of this file.")
        return con
    if BACKEND == "duckdb":
        import duckdb
        if not os.path.exists(DUCKDB_PATH):
            sys.exit(f"ERROR: duckdb file not found: {DUCKDB_PATH}")
        return duckdb.connect(DUCKDB_PATH)
    if BACKEND == "parquet":
        import duckdb
        con = duckdb.connect()
        for alias, fname in PARQUET_FILES.items():
            path = os.path.join(PARQUET_DIR, fname)
            if not os.path.exists(path):
                sys.exit(f"ERROR: parquet file not found: {path}")
            con.execute(f"CREATE VIEW {alias} AS SELECT * FROM read_parquet('{path}')")
        return con
    if BACKEND == "postgres":
        try:
            import sqlalchemy
        except ImportError:
            sys.exit("ERROR: pip install sqlalchemy psycopg2-binary  (for BACKEND='postgres')")
        return sqlalchemy.create_engine(POSTGRES_URI).connect()
    sys.exit(f"ERROR: unknown BACKEND {BACKEND!r}")


def table_names():
    if BACKEND in ("parquet", "csv"):
        return dict(diagnoses="diagnoses", admissions="admissions", discharge="discharge")
    return dict(diagnoses=TBL_DIAGNOSES, admissions=TBL_ADMISSIONS, discharge=TBL_DISCHARGE)


def query(con, sql):
    if BACKEND == "postgres":
        import pandas as pd
        return pd.read_sql(sql, con)
    return con.execute(sql).df()


def dry_run(con):
    print(f"backend={BACKEND}")
    names = table_names()
    extra = {"icustays": "icustays"} if BACKEND in ("parquet", "csv") else {"icustays": TBL_ICUSTAYS}
    ok = True
    for alias, tbl in {**names, **extra}.items():
        try:
            n = query(con, f"SELECT COUNT(*) AS n FROM {tbl}")["n"].iloc[0]
            print(f"  OK  {alias:<12} {tbl:<32} rows={n:,}")
        except Exception as exc:
            ok = False
            print(f"  FAIL {alias:<12} {tbl:<32} {str(exc).splitlines()[0][:90]}")
    print("\nAll tables reachable — safe to run without --dry-run."
          if ok else "\nFix the table names in the CONFIG block above, then re-run --dry-run.")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="validate connection + tables only")
    args = ap.parse_args()

    con = connect()
    if args.dry_run:
        sys.exit(0 if dry_run(con) else 1)

    print("STAGE 1  cohort extraction (ICD seq_num 1-3)")
    dx = query(con, COHORT_SQL.format(**table_names()))
    print(f"  pulled {len(dx):,} diagnosis rows")

    cohort = build_cohort(dx)
    inc = included(cohort)
    cohort.to_csv(COHORT_OUT, index=False)

    print(f"\n  included: {len(inc):,} admissions   excluded: {len(cohort)-len(inc):,}")
    print("\n  by disease:")
    for disease, n in inc["disease_category"].value_counts().items():
        note = ""
        if disease == "tb":
            note = "   <-- brief: only use TB if n>=50" + ("  (OK)" if n >= 50 else "  (BELOW THRESHOLD — skip TB)")
        print(f"    {disease:<22} {n:>6,}{note}")
    print("\n  exclusions:")
    ex = cohort[cohort["excluded_reason"].notna()]["excluded_reason"].value_counts()
    for reason, n in ex.items():
        print(f"    {reason:<28} {n:>6,}")
    print(f"  full cohort written -> {COHORT_OUT}")

    print("\nSTAGE 2  frozen eval-set draw (BEFORE any note reading)")
    ev = draw_eval_set(inc, per_disease=EVAL_PER_DISEASE)
    ev.to_csv(EVAL_OUT, index=False)
    print(f"  {len(ev)} records -> {EVAL_OUT}")
    print(f"  {ev['disease_category'].value_counts().to_dict()}")

    print("\nNEXT:")
    print("  1. Do NOT open the eval-set notes except for scoring.")
    print("  2. Read 20-30 NON-eval notes; run sections.detect_sections() alongside and")
    print("     log every header it misses (see docs/DAY1-2_PROTOCOL.md).")
    print("  3. Hand-annotate >=10 records into gold.jsonl (schema in src/schema.py).")
    print("  4. Send the real PE header strings + negation phrasings back to build the")
    print("     Llama extractor against actual documentation patterns.")


if __name__ == "__main__":
    main()
