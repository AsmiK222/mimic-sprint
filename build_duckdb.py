#!/usr/bin/env python
"""
Build `mimic.duckdb` from the four MIMIC-IV files this sprint actually needs.

    python build_duckdb.py --check     # verify the files are where you say, no work
    python build_duckdb.py             # build the database

You do NOT need all of MIMIC-IV. A recursive download pulls tens of GB (chartevents,
labevents, ...) that this sprint never touches. Required files only:

    hosp/diagnoses_icd.csv.gz     cohort definition (ICD codes)      ~ tens of MB
    hosp/admissions.csv.gz        admission_location -> LTCF exclusion
    icu/icustays.csv.gz           ICU vs ward -> severity stratum
    note/discharge.csv.gz         the discharge summaries            ~ largest file
    ed/triage.csv.gz              OPTIONAL: triage vitals (SpO2) for severity

Download them individually (credentialed) — see docs/DOWNLOAD.md.
DuckDB reads .csv.gz directly, so nothing needs unzipping first.
"""
from __future__ import annotations
import argparse, os, sys

# =============================== CONFIG ====================================
# Folder containing the downloaded MIMIC files. Keep PhysioNet's subfolder layout
# (hosp/ icu/ note/ ed/) or set the individual paths below.
MIMIC_ROOT = r"D:\mimic-iv"

FILES = {
    "diagnoses_icd": os.path.join(MIMIC_ROOT, "hosp", "diagnoses_icd.csv.gz"),
    "admissions":    os.path.join(MIMIC_ROOT, "hosp", "admissions.csv.gz"),
    "icustays":      os.path.join(MIMIC_ROOT, "icu",  "icustays.csv.gz"),
    "discharge":     os.path.join(MIMIC_ROOT, "note", "discharge.csv.gz"),
}
OPTIONAL_FILES = {
    "triage":        os.path.join(MIMIC_ROOT, "ed",   "triage.csv.gz"),
}
OUT_DB = "mimic.duckdb"
# ===========================================================================


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f}{unit}" if unit != "B" else f"{n}B"
        n /= 1024


def check() -> bool:
    ok = True
    print(f"MIMIC_ROOT = {MIMIC_ROOT}\n")
    for name, path in FILES.items():
        if os.path.exists(path):
            print(f"  OK       {name:<16} {human(os.path.getsize(path)):>9}  {path}")
        else:
            ok = False
            print(f"  MISSING  {name:<16} {'':>9}  {path}")
    for name, path in OPTIONAL_FILES.items():
        state = "OK" if os.path.exists(path) else "absent (optional)"
        size = human(os.path.getsize(path)) if os.path.exists(path) else ""
        print(f"  {state:<8} {name:<16} {size:>9}  {path}")
    print("\nAll required files present — safe to build." if ok else
          "\nMissing required files. Fix MIMIC_ROOT above, or download them "
          "(see docs/DOWNLOAD.md).")
    return ok


def build():
    try:
        import duckdb
    except ImportError:
        sys.exit("ERROR: pip install duckdb")

    if os.path.exists(OUT_DB):
        print(f"NOTE: {OUT_DB} already exists; tables will be replaced.")
    con = duckdb.connect(OUT_DB)

    todo = dict(FILES)
    for name, path in OPTIONAL_FILES.items():
        if os.path.exists(path):
            todo[name] = path

    for name, path in todo.items():
        print(f"loading {name} ...", end=" ", flush=True)
        # all_varchar avoids type-inference surprises on ICD codes with leading zeros
        # (e.g. '011' for TB must NOT become the integer 11)
        con.execute(f"""
            CREATE OR REPLACE TABLE {name} AS
            SELECT * FROM read_csv_auto('{path.replace(chr(92), '/')}', all_varchar=true)
        """)
        n = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        print(f"{n:,} rows")

    print("\nsanity checks:")
    # ICD codes must have kept leading zeros
    sample = con.execute("""
        SELECT icd_code FROM diagnoses_icd
        WHERE icd_version='9' AND icd_code LIKE '0%' LIMIT 1
    """).fetchall()
    print(f"  leading-zero ICD codes preserved: {'yes' if sample else 'NONE FOUND — check dtype'}")
    # discharge notes joinable to diagnoses
    j = con.execute("""
        SELECT COUNT(*) FROM (
          SELECT DISTINCT d.hadm_id FROM discharge d
          JOIN diagnoses_icd x ON x.hadm_id = d.hadm_id LIMIT 100000)
    """).fetchone()[0]
    print(f"  discharge<->diagnoses join works: {j:,} matched hadm_ids (sampled)")
    con.close()

    print(f"\nBuilt {OUT_DB}. Now set in run_cohort.py:")
    print('  BACKEND        = "duckdb"')
    print(f'  DUCKDB_PATH    = "{os.path.abspath(OUT_DB)}"')
    print('  TBL_DIAGNOSES  = "diagnoses_icd"')
    print('  TBL_ADMISSIONS = "admissions"')
    print('  TBL_DISCHARGE  = "discharge"')
    print('  TBL_ICUSTAYS   = "icustays"')
    print("\nThen:  python run_cohort.py --dry-run")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify files exist, build nothing")
    args = ap.parse_args()
    if args.check:
        sys.exit(0 if check() else 1)
    if not check():
        sys.exit(1)
    print()
    build()
