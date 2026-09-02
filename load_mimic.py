#!/usr/bin/env python
"""
Build `mimic.duckdb` from the MIMIC-IV files you downloaded from PhysioNet.

    python load_mimic.py --check     # verify the files are where you say, load nothing
    python load_mimic.py             # build mimic.duckdb

You do NOT need the full MIMIC-IV download for this sprint. Only four files are used:

  from MIMIC-IV v3.1        (physionet.org/content/mimiciv/3.1/)
    hosp/diagnoses_icd.csv.gz    <- disease cohort (ICD-9/10, seq_num)
    hosp/admissions.csv.gz       <- admission_location (LTCF exclusion), timing
    icu/icustays.csv.gz          <- ICU vs ward severity fallback
  from MIMIC-IV-Note v2.2   (physionet.org/content/mimic-iv-note/2.2/)
    note/discharge.csv.gz        <- the discharge summaries themselves (the big one)

  OPTIONAL, for the SpO2 severity supplement:
  from MIMIC-IV-ED          (physionet.org/content/mimic-iv-ed/)
    ed/triage.csv.gz             <- triage vitals (o2sat, temperature, resprate)

Everything stays local: duckdb reads the .csv.gz directly, no decompression step,
no data leaves the machine.
"""
from __future__ import annotations
import argparse, os, sys

# =============================== CONFIG ====================================
# Point these at wherever you downloaded the files. Use the full path to each
# .csv.gz. Set TRIAGE to None if you skip MIMIC-IV-ED.
FILES = {
    "diagnoses_icd": r"D:\mimic\hosp\diagnoses_icd.csv.gz",
    "admissions":    r"D:\mimic\hosp\admissions.csv.gz",
    "icustays":      r"D:\mimic\icu\icustays.csv.gz",
    "discharge":     r"D:\mimic\note\discharge.csv.gz",
    "triage":        None,   # e.g. r"D:\mimic\ed\triage.csv.gz"  (optional)
}
OUT_DB = "mimic.duckdb"
# ===========================================================================


def check() -> bool:
    ok = True
    print("checking source files:\n")
    for name, path in FILES.items():
        if path is None:
            print(f"  --   {name:<16} (skipped — optional)")
            continue
        if os.path.exists(path):
            size_mb = os.path.getsize(path) / 1e6
            print(f"  OK   {name:<16} {size_mb:>9,.1f} MB   {path}")
        else:
            ok = False
            print(f"  MISS {name:<16} {'':>9}      {path}")
    print("\nAll required files found — safe to run without --check."
          if ok else
          "\nFix the paths in the CONFIG block above. Download links are in this\n"
          "file's docstring; you only need these four files, not all of MIMIC-IV.")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify file paths only")
    ap.add_argument("--out", default=OUT_DB)
    args = ap.parse_args()

    if args.check:
        sys.exit(0 if check() else 1)
    if not check():
        sys.exit(1)

    import duckdb
    con = duckdb.connect(args.out)
    print(f"\nbuilding {args.out} ...\n")

    for name, path in FILES.items():
        if path is None:
            continue
        p = path.replace("\\", "/")          # duckdb wants forward slashes
        print(f"  loading {name} ...", end=" ", flush=True)
        # all_varchar avoids type-inference surprises on ICD codes ('486' must not
        # become an integer, and codes like 'V1234' must not break a numeric guess)
        con.execute(
            f"CREATE OR REPLACE TABLE {name} AS "
            f"SELECT * FROM read_csv_auto('{p}', all_varchar=True, compression='gzip')"
        )
        n = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        print(f"{n:,} rows")

    print("\nsanity checks:")
    cols = {r[0] for r in con.execute("DESCRIBE diagnoses_icd").fetchall()}
    for need in ("subject_id", "hadm_id", "seq_num", "icd_code", "icd_version"):
        print(f"  {'OK  ' if need in cols else 'MISS'} diagnoses_icd.{need}")
    dcols = {r[0] for r in con.execute("DESCRIBE discharge").fetchall()}
    for need in ("hadm_id", "text"):
        print(f"  {'OK  ' if need in dcols else 'MISS'} discharge.{need}")

    con.close()
    print(f"\nDONE -> {os.path.abspath(args.out)}")
    print("\nNEXT: in run_cohort.py set")
    print('  BACKEND = "duckdb"')
    print(f'  DUCKDB_PATH = "{args.out}"')
    print('  TBL_DIAGNOSES = "diagnoses_icd"')
    print('  TBL_ADMISSIONS = "admissions"')
    print('  TBL_DISCHARGE = "discharge"')
    print('  TBL_ICUSTAYS = "icustays"')
    print("then:  python run_cohort.py --dry-run")


if __name__ == "__main__":
    main()
