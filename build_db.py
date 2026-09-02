#!/usr/bin/env python
"""
Build `mimic.duckdb` from the PhysioNet .csv.gz downloads. Credentialed infra only.

    python build_db.py --dry-run    # list which files were found / missing
    python build_db.py              # build the duckdb file

You do NOT need all of MIMIC-IV. This sprint needs four tables (plus one optional):

  from MIMIC-IV v3.1        hosp/diagnoses_icd.csv.gz     (~30 MB)   REQUIRED
                            hosp/admissions.csv.gz        (~20 MB)   REQUIRED
                            icu/icustays.csv.gz           (~ 3 MB)   REQUIRED (severity fallback)
  from MIMIC-IV-Note v2.2   note/discharge.csv.gz         (~1-2 GB)  REQUIRED (the notes)
  from MIMIC-IV-ED v2.2     ed/triage.csv.gz              (~30 MB)   OPTIONAL (SpO2 supplement)

Point DOWNLOAD_DIR at wherever you saved them. Subfolders are searched too, so the
PhysioNet directory layout (physionet.org/files/mimiciv/3.1/hosp/...) works as-is.

DuckDB reads .csv.gz directly — no decompression step needed.
"""
from __future__ import annotations
import argparse, os, sys, glob

# =============================== CONFIG ====================================
DOWNLOAD_DIR = r"D:\mimic-iv"      # folder containing the .csv.gz files (searched recursively)
OUT_DB = "mimic.duckdb"            # written next to this script
# ===========================================================================

# logical name -> (filename to find, required?)
WANTED = {
    "diagnoses_icd": ("diagnoses_icd.csv.gz", True),
    "admissions":    ("admissions.csv.gz",    True),
    "icustays":      ("icustays.csv.gz",      True),
    "discharge":     ("discharge.csv.gz",     True),
    "triage":        ("triage.csv.gz",        False),
}


def find_files(root: str) -> dict:
    """Locate each wanted file anywhere under root. Returns name -> path|None."""
    found = {}
    for name, (fname, _req) in WANTED.items():
        hits = glob.glob(os.path.join(root, "**", fname), recursive=True)
        # prefer the shallowest match, and avoid the 100-patient demo subset
        hits = [h for h in hits if "demo" not in h.lower()]
        found[name] = min(hits, key=lambda p: p.count(os.sep)) if hits else None
    return found


def report(found: dict) -> bool:
    ok = True
    print(f"searching: {DOWNLOAD_DIR}\n")
    for name, (fname, required) in WANTED.items():
        path = found[name]
        if path:
            size = os.path.getsize(path) / 1e6
            print(f"  FOUND    {name:<15} {size:>9,.1f} MB   {path}")
        elif required:
            ok = False
            print(f"  MISSING  {name:<15} {'':>9}      need {fname}  <-- REQUIRED")
        else:
            print(f"  skip     {name:<15} {'':>9}      {fname} not found (optional)")
    if not ok:
        print("\nRequired files missing. Download them from PhysioNet (see header of this file),")
        print("or fix DOWNLOAD_DIR above.")
    return ok


def build(found: dict) -> None:
    import duckdb
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), OUT_DB)
    if os.path.exists(out):
        os.remove(out)
    con = duckdb.connect(out)
    for name, path in found.items():
        if not path:
            continue
        print(f"  loading {name} ...", end="", flush=True)
        # all_varchar keeps ICD codes as text (leading zeros in ICD-9 matter, e.g. '011')
        con.execute(
            f"CREATE TABLE {name} AS "
            f"SELECT * FROM read_csv_auto('{path.replace(chr(92), '/')}', all_varchar=True)"
        )
        n = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        print(f" {n:,} rows")
    con.close()
    print(f"\nBuilt {out}")
    print("\nNEXT: in run_cohort.py set")
    print('  BACKEND        = "duckdb"')
    print(f'  DUCKDB_PATH    = "{OUT_DB}"')
    print('  TBL_DIAGNOSES  = "diagnoses_icd"')
    print('  TBL_ADMISSIONS = "admissions"')
    print('  TBL_DISCHARGE  = "discharge"')
    print('  TBL_ICUSTAYS   = "icustays"')
    print("then:  python run_cohort.py --dry-run")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="only report which files were found")
    args = ap.parse_args()

    if not os.path.isdir(DOWNLOAD_DIR):
        sys.exit(f"ERROR: DOWNLOAD_DIR does not exist: {DOWNLOAD_DIR}\n"
                 f"Edit the CONFIG block at the top of this file.")
    found = find_files(DOWNLOAD_DIR)
    ok = report(found)
    if args.dry_run or not ok:
        sys.exit(0 if ok else 1)
    print()
    build(found)


if __name__ == "__main__":
    main()
