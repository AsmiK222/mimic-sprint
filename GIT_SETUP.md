# Pushing this repo to git — DUA-safe procedure

This repo touches credentialed MIMIC data. MIMIC files and anything derived from them
(cohort.csv, gold*.jsonl, findings.jsonl, DELIVERABLE.md, the notes, the DB) must NEVER
be pushed. `.gitignore` blocks them and `git_safety_check.py` verifies it automatically.

Run everything below from INSIDE `treble_respire/`.

## 1. Initialise and stage
```bash
git init
git add .gitignore        # ignore rules FIRST, before anything else
git add .
```

## 2. MANDATORY safety gate (do not skip)
```bash
python git_safety_check.py
```
- Prints **DUA SAFETY CHECK: PASSED** (exit 0) → safe to continue.
- Prints **FAILED** and lists offending files → STOP. For each listed file:
  `git rm --cached <file>`  (keeps your local copy, unstages it), then re-run the check.
It inspects tracked, staged, AND untracked-not-ignored files, so a stray data file cannot
slip through even if `.gitignore` has a gap.

## 3. Commit
```bash
git commit -m "TreBle Respire Layer 3: extraction + CPT/validity + pgmpy pipeline"
```

## 4. Push to a PRIVATE remote
```bash
git remote add origin <your-private-repo-url>
git branch -M main
git push -u origin main
```
Use a **private** repo — even the code + decision log is internal MUSE work.

## 5. (Recommended) make the gate automatic on every commit
```bash
printf '#!/bin/sh\npython git_safety_check.py || exit 1\n' > .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```
After this, git refuses any commit that would include patient-derived data.

---
### What gets pushed (safe)
All `*.py`, `tests/`, `bn/`, `src/`, `docs/`, `presentation/` (`.tex`/`.md`/`.js` + the
compiled `.pdf`/`.docx` — aggregate stats only), `README.md`, `DECISION_LOG.md`,
`COMPARISON_SESSION.md`, `requirements.txt`, `.gitignore`, `git_safety_check.py`.

### What never gets pushed (DUA)
Any `*.csv` / `*.csv.gz` / `*.jsonl` / `*.duckdb` / `*.parquet`, `cohort.csv`,
`eval_set_100.csv`, `gold*.jsonl`, `findings.jsonl`, `extraction_meta.jsonl`,
`annotate*sheet.csv`, `header_misses.log`, `DELIVERABLE.md`, and any `mimic_data/`.
