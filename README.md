# TreBle Respire — Layer 3 CPT Sprint

Pipeline that extracts admission-exam auscultation findings from MIMIC-IV discharge
summaries and turns them into validity-assessed conditional probability tables (CPTs)
for the Layer 3 Bayesian network. Calibration uses the **low-severity** stratum; disease
priors are **not** taken from MIMIC (they come from the Indian clinical study).

> Runs on credentialed infra only. No MIMIC data leaves the machine (local Llama, no
> external APIs). Data + derived files are git-ignored under the PhysioNet DUA.

## Run order (on credentialed infra)
```bash
pip install -r requirements.txt          # pandas, duckdb, pgmpy, numpy
python run_tests.py                       # 8 suites, no data needed -> ALL SUITES PASS

# 1. cohort + frozen eval set  (edit MIMIC_DIR + table names in run_cohort.py first)
python run_cohort.py --dry-run
python run_cohort.py

# 2. extractor: confirm the local model, then validate on an INDEPENDENT blind gold
python llm_smoke.py                       # needs Ollama + llama3 running
python annotate_export.py --n 12          # fill annotate_sheet.csv in Excel...
python annotate_import.py                 # ...-> gold_blind.jsonl
python score_extractor.py --llm --gold gold_blind.jsonl

# 2b. (to close must-have #2 on the SHARED benchmark) annotate the eval set itself:
python annotate_export.py --eval --n 20   # fill annotate_eval_sheet.csv...
python annotate_import.py                 # (point it at the eval sheet)
python score_extractor.py --llm --gold gold_eval.jsonl

# 3. full extraction (stratified sample) + assemble the deliverable
python run_extraction.py --per-disease 500
python build_deliverable.py               # -> DELIVERABLE.md
```

## Layout
```
src/
  schema.py       shared finding record (the audit contract)
  cohort.py       ICD-9/10 selection, overlap priority, exclusions
  sections.py     admission-vs-discharge exam detector  (THE key distinction)
  templates.py    template-propagation guard (Parsing Challenge 1)
  extract.py      rule-based extractor + negation scope (backstop)
  extract_llm.py  local-Llama extractor (Ollama) w/ schema validation + neg-recovery
  severity.py     ICU/ward stratification, SpO2 -3pp helper
  eval_set.py     frozen stratified 100-record draw
  stats.py        Wilson score CIs
  cpt.py          CPTs + validity + co-occurrence + zone-coverage + pgmpy emission
  evaluate.py     P/R scorer (sound type / location / negation, separately)
  limitations.py  known-limitations register
  _bootstrap.py   import guard (right-dir + no PyPI shadowing)
bn/consolidation_demo.py    pgmpy sanity checks
tests/                      8 suites (all logic verified without MIMIC data)
presentation/               Beamer slides (.tex+.pdf), presenter notes, Word report
DECISION_LOG.md             every decision + the full recheck (D0-D22)
COMPARISON_SESSION.md       the 30-min review brief
```

## Status vs brief (must-haves)
- **#1 pgmpy sanity checks** — PASS (P(focal|consol)=0.70, P(bilateral wheeze|obstr)=0.65, non-flat).
- **#2 extraction accuracy** — F1 0.93 sound type / 1.00 negation / 0.80 location, **multi-finding
  reported separately**, on an independent 12-record blind gold. *Open:* not yet scored on the shared
  100-record eval set (path wired: `--eval`).
- **#3 CPT validity per disease** — DONE, Section 2.1 format, 5 powered cohorts.

Should-haves (severity strata, extraction rate, template counts, co-occurrence) all DONE.
Nice-to-have #13 (zone-disease co-occurrence for Layer 2) intentionally not done — lowest priority.
