#!/usr/bin/env python
"""
DUA safety gate — run BEFORE every git commit/push, from inside treble_respire/.

    python git_safety_check.py

It inspects what git would actually track and HARD-FAILS (exit 1) if any file matching
a MIMIC/patient-derived pattern is staged or committed. Green (exit 0) means the working
tree is safe to push. This is a machine check, not a reminder — because files have moved
around a lot and a manual eyeball is not good enough for credentialed clinical data.

Requires git installed and a repo initialised (git init) in this folder.
"""
from __future__ import annotations
import subprocess, sys, re, os

os.chdir(os.path.dirname(os.path.abspath(__file__)))

# A path is a DUA violation if it is patient DATA — judged by data file extension,
# a MIMIC data directory, or the one derived doc that can carry ids. Source code
# (src/cohort.py, run_cohort.py, ...) is explicitly NOT flagged.
DATA_EXT = (".csv", ".csv.gz", ".gz", ".tsv", ".jsonl", ".duckdb", ".parquet")
_MIMIC_DIR = re.compile(r"(^|/)mimic[_-]?data(/|$)", re.I)


def is_forbidden(path: str) -> bool:
    low = path.lower()
    base = os.path.basename(low)
    if base == "deliverable.md":          # may contain hadm_ids
        return True
    if any(low.endswith(ext) for ext in DATA_EXT):
        return True
    if _MIMIC_DIR.search(low):
        return True
    return False


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def main():
    # is this a git repo?
    if _git("rev-parse", "--is-inside-work-tree").returncode != 0:
        print("No git repo here yet. Run:  git init   (then re-run this check).")
        sys.exit(2)

    if not os.path.exists(".gitignore"):
        print("FAIL: no .gitignore present. Do not commit without it.")
        sys.exit(1)

    # everything git currently tracks, plus everything staged, plus untracked-not-ignored
    tracked = _git("ls-files").stdout.split()
    staged = _git("diff", "--cached", "--name-only").stdout.split()
    # untracked files that are NOT ignored (i.e. a plain `git add .` would grab them)
    untracked = _git("ls-files", "--others", "--exclude-standard").stdout.split()

    def hits(paths):
        return sorted(set(p for p in paths if is_forbidden(p)))

    problems = {
        "TRACKED/committed": hits(tracked),
        "STAGED for commit": hits(staged),
        "UNTRACKED (a `git add .` would include these)": hits(untracked),
    }

    any_problem = any(problems.values())
    if any_problem:
        print("=" * 66)
        print("DUA SAFETY CHECK: FAILED — patient-derived files detected")
        print("=" * 66)
        for label, files in problems.items():
            if files:
                print(f"\n[{label}]")
                for f in files:
                    print(f"    {f}")
        print("\nThese are under the PhysioNet DUA and MUST NOT be pushed.")
        print("Fix:")
        print("  - if TRACKED/STAGED:  git rm --cached <file>   (keeps the local file)")
        print("  - if UNTRACKED: they'd be caught only by .gitignore — add the pattern.")
        print("Re-run this check until it passes before committing/pushing.")
        sys.exit(1)

    print("=" * 66)
    print("DUA SAFETY CHECK: PASSED")
    print("=" * 66)
    print(f"git tracks {len(tracked)} files; none match a MIMIC/derived pattern.")
    print("Untracked-but-not-ignored files are also clean.")
    print("Safe to commit and push.")
    sys.exit(0)


if __name__ == "__main__":
    main()
