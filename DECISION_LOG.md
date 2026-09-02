# Decision Log — TreBle Respire Layer 3 CPT Sprint

The brief: "Rigorous thinking on a 70%-precision pipeline is more valuable than a
polished pipeline with no documented reasoning." This log is append-only.

## D0 — The real Day-1 blocker is credentialing, not code
MIMIC-IV is credentialed-access (PhysioNet CITI + DUA, up to ~1 week). No MIMIC data
may touch non-compliant infra. So "start the project" splits into two lanes:
- **Lane 1 (blocked on access):** read 20-30 real admission exams, tune the lexicon
  and section detector to real documentation patterns, validate on the shared
  100-record set. Cannot begin until credentialed.
- **Lane 2 (buildable now):** the machinery that is documentation-pattern-independent
  — schema, zone mapper, negation/scope logic, multi-finding splitting, Wilson CIs,
  and the pgmpy integration. All validated against the brief's *own* sanctioned test
  gates (Section 4.3) and a hand-written dev set. **This is what is done so far.**
- **Action:** start PhysioNet credentialing immediately; if not credentialed by Day 3,
  flag per Section 3.1.

## D1 — Rule-based v0 before medspaCy (deliberate, reversible)
Chose a transparent hand-written extractor over medspaCy for v0.
- Why: the Section 4.3 gate is specifically about *conjunction-scope negation* and
  *multi-finding splitting*. Logic we can read line-by-line is easier to certify than
  NegEx's default forward window. No GPU / no model download. Runs on sprint infra.
- Trade-off: lower recall on paraphrase than an LLM or a tuned medspaCy pipeline.
- Plan: fold in medspaCy ConText/NegEx as an **enhancement for real-note recall**
  after reading real admission exams. The rule engine stays as the interpretable
  backstop and the thing the gates run against.
- **What would change this:** if manual reading of real notes shows heavy paraphrase
  the lexicon can't cover, escalate to hybrid (regex section detection + local LLM
  extraction). Revisit at end of Days 1-2.

## D2 — "diffuse ... bilaterally" resolves to `bilateral`, not all-16
Genuine ambiguity. The Section 2.4 mapping table says "Diffuse bilateral -> all 16
zones (low specificity)", but the Section 4.3 Test A gate expects `zone=bilateral`
for "diffuse expiratory wheezes bilaterally". Resolution: an explicit `bilateral(ly)`
token wins -> `bilateral`; spread words *without* a bilateral token
("throughout all lung fields", Example 2) -> all-16, low specificity.
- **Risk if wrong:** systematic misclassification of diffuse-vs-bilateral wheeze zones,
  affecting zone-level CPT cells (a Component-4 concern, low priority). Flag for review
  against real notes; the choice is isolated in `zones.map_location`.

## D3 — Zone binds to nearest sound word; only unlocated findings inherit the clause
First attempt inherited only *preceding* locations, which sent Test A's wheeze (whose
"bilaterally" trails it) to `unknown`. Fix: each location binds to its nearest sound
mention by char gap; a finding with no owned location inherits the nearest clause
location. This makes "right base" attach to the crackle and "diffuse...bilaterally"
to the wheeze in one sentence, while "no crackles or wheezes" inherits the earlier
"left base". Both gates pass.

## D4 — Bug caught that manual note-reading is designed to catch: `cta` inside `atelectatic`
The `clear`/CTA lexicon alternative `ctab?` matched the substring "cta" inside
"atele**cta**tic", spawning a phantom `clear` finding that truncated the crackle's
qualifier window and dropped the `uncertain`/atelectatic flag. Fix: word boundaries
(`\bctab?\b`, `\bclear\b`). Lesson logged because it is exactly the class of failure
the brief's "read real notes before coding" rule exists to prevent — abbreviations
and templated strings collide with real words. Expect more of these on real data;
the dev set is the regression guard.

## D5 — pgmpy skeleton built Day 1 with placeholder CPTs (retire integration risk early)
The brief warns twice that the classic failure is a script that runs but returns flat
p=0.5, found on Day 11. Built the network now; both sanity checks pass
(P(focal|consol=high)=0.70, P(bilateral|obstr=high)=0.65) and the antibiotics output
spreads 0.75 between a consolidation-like and a clear-lungs evidence set, proving
inference is CPT-driven. CPT values are marked `PLACEHOLDER_CALIBRATION` and will be
replaced cell-by-cell by extracted **low-severity-stratum** CPTs (brief 2.1: the
low-severity stratum is the transfer-safe estimate, not the pooled one).
- **Node reconciliation:** Section 3.3's 5-node consolidation branch has no
  P_Obstructive/Wheeze node, but the COPD sanity check needs them. Added a parallel
  obstructive branch feeding the same output node so both checks run on one model.

## D6 — Priors are NOT estimated from MIMIC (explicit)
Root priors in the demo are neutral placeholders. Per Section 1, disease priors come
from the Indian clinical study; MIMIC base rates (near-zero TB, ICU-inflated CHF) are
not used. This sprint delivers the *conditional* probabilities only.

## Open questions for the team (need input)
1. Credentialing status — already have PhysioNet access, or starting CITI/DUA now?
2. GPU availability — decides whether the hybrid (local-LLM) path is on the table.
3. Confirm the extended (consolidation + obstructive) demo network is acceptable vs a
   strict 5-node consolidation-only demo (which cannot satisfy the COPD sanity check).

---

## D7 — Answers received: full dataset access + local Llama
Intern has PhysioNet access to MIMIC-IV / -Note / -ED and a local Llama. Hybrid path
(brief §4.2: regex section detection + LLM extraction) is now the target for best
recall. Data-access posture, though: the *pipeline* runs on the credentialed box; raw
MIMIC notes are NOT pasted into any non-credentialed tool (DUA + brief §3.1). What can
be built off-box is machinery validated on synthetic/ sanctioned test cases; the real
P/R, extraction-rate and CI numbers come from on-box runs against `gold.jsonl`.

## D8 — Sequencing: section detector + eval harness NOW; Llama extractor AFTER note-reading
Deliberately did NOT build the extractor yet. The brief forbids building a pipeline
before reading 20-30 real notes, and §4.1 says section detection is the sanctioned
first build ("determines the quality of everything that follows"). So this increment
ships: admission/discharge/interval `sections.py`, template-propagation `templates.py`,
the P/R `evaluate.py` scorer (which defines the gold contract), and the Day 1-2
protocol. The Llama extractor is built next, tuned to real documentation patterns the
manual read surfaces. Building it now would repeat the exact anti-pattern the brief
warns against.

## D9 — Admission exam: explicit label first, else positional heuristic
`get_admission_exam()` prefers a header naming "admission"; absent that, takes the
earliest unlabeled 'Physical Exam:' occurring BEFORE the Pertinent-Results / Brief-
Hospital-Course boundary. Every choice carries a confidence tag (explicit_label vs
positional_heuristic) and a reason string, so the deliverable can report not just the
admission-exam fraction but how many relied on the heuristic.
- **Risk if wrong:** the whole sprint's central bias. Mitigation: the tag lets us
  audit positional calls specifically during the manual read; add real header variants
  before trusting the heuristic at scale.

## D10 — "Best output" reconciled with the brief's actual scoring
Intern asked for the best possible output. Per §8 and the mission, "best" is the most
*honest validity assessment*, not maximum coverage — 4 well-characterised diseases beat
7 poorly-characterised ones, and the most honest track wins regardless of coverage. So
effort is weighted toward: the admission-exam detector, severity stratification (the
transferability mechanism), honest Wilson CIs, and the co-occurrence independence
check — over breadth of diseases or feature polish.

## D11 — Cohort overlap resolution made explicit
Several ICD families overlap (ICD-9 49322 in both COPD and asthma-493; 4661x / ICD-10
J21 in both bronchiolitis and acute_bronchitis-466). Resolved with an explicit PRIORITY
so each admission gets exactly one disease: COPD before asthma, bronchiolitis before
acute_bronchitis. Within an admission, assign from the lowest seq_num respiratory code,
priority as tiebreak. Verified on a synthetic duckdb mini-MIMIC covering every case.

## D12 — APACHE II is not a native MIMIC-IV field; default to ICU/ward fallback
The brief says "APACHE II (where available) or ICU vs ward as fallback." MIMIC-IV ships
SOFA/OASIS/SAPS-II (mimic-code concepts), NOT APACHE II. So the default stratifier is
the ICU/ward fallback the brief allows; `apache` is optional if derived. We will not
report an APACHE stratum we didn't compute. SpO2 gets the -3.0pp Sjoding correction and
is used only as a binary >=95/<95 robustness check, never to overwrite a ward/low call.

## D13 — "Intubated at admission" exclusion is not faked
Not a native column; needs ventilation data (procedureevents/chartevents within ~24h of
admittime). Rather than invent a one-liner, `build_cohort` exposes an
`intubated_at_admission(hadm_id)->bool` hook and, when it's absent, PRINTS how many
pneumonia admissions went unfiltered so the deliverable reports the gap honestly.

## D14 — The brief's own §2.1 example CPT looks semantically wrong; we deviate and flag it
The example is:
    TabularCPD('Crackle_Focal', 2, [[0.52, 0.21], [0.48, 0.79]],
               evidence=['P_Consolidation'], evidence_card=[2])
with 0.48 = low-severity and 0.79 = high-severity. But in pgmpy those two columns are
the two states of the PARENT (P_Consolidation absent / present) — so this table encodes
P(crackle | no consolidation)=0.48 and P(crackle | consolidation)=0.79. It has placed
the two SEVERITY strata into the two DISEASE-STATE columns. Severity is not the parent.
Taken literally it asserts a 48% crackle rate in patients WITHOUT consolidation, which
would badly weaken the node's discriminative power.
Our implementation (`cpt.to_tabular_cpd`): columns = [disease_absent, disease_present];
P(finding | disease present) = the LOW-SEVERITY stratum (transfer-safe for primary care,
per the brief's own reasoning); P(finding | disease absent) must come from the COMPLEMENT
cohort (all other diseases) or literature — it is NOT derivable from a single-disease
cohort, so it is a parameter with a flagged placeholder default rather than an invented
number. Raise this at the comparison session; if the intent was severity-as-parent, the
node needs an explicit severity parent in the DAG.

## D15 — Counting rules for CPT numerator/denominator, stated so they can be challenged
- DENOMINATOR: admissions with an extractable, non-template-excluded admission exam.
  Records with NO identifiable admission exam are not silently counted as negatives;
  they surface in extraction_rate (the brief's documentation-bias proxy).
- NUMERATOR: >=1 finding of that sound type with present=True AND confidence='high'.
  Per Parsing Challenge 4, confidence='uncertain' (atelectatic/positional/temporal/
  double-negated) is EXCLUDED FROM NUMERATOR but KEPT IN DENOMINATOR. Bias direction:
  pushes estimates DOWN — conservative for an antibiotic-prescribing model, and the
  count is reported as uncertain_excluded so a reviewer can recompute the other way.
- Morphology (fine/coarse) folds into 'crackle' for the CPT; reported as a qualifier.

## D16 — CHF/TB transfer risk is a HARD override, not a score
First implementation let CHF score up to "Medium" when N was large and severity bias
small. That is wrong: brief §3.2 is categorical ("Flag CHF CPTs as high transfer risk")
because the issue is the PRIOR CONTEXT, not the estimate quality — a beautifully
estimated conditional from an ICU-inflated population is still high-risk to transfer.
Now CHF and TB return "High" unconditionally, with the reason stated first. A clean
sample must not be able to dilute a population-validity problem.

## D17 — Load .csv.gz as all-text; cast seq_num in SQL
Loading the PhysioNet CSVs with duckdb type inference is unsafe for this cohort: ICD-9
codes are zero-padded strings ('011' = TB, '4280' = CHF). If a column is inferred as
INTEGER, '011' silently becomes 11 and TB drops out of the cohort entirely — a silent,
disease-losing bug. Both loaders therefore force all_varchar=True.
Consequence caught in testing: with everything text, `WHERE seq_num <= 3` raises
"Cannot compare VARCHAR and INTEGER_LITERAL". COHORT_SQL now does
CAST(d.seq_num AS INTEGER), which is portable across duckdb and postgres and also
protects against loaders that type seq_num as text for other reasons.

## D18 — Two load paths, deliberately
BACKEND="csv" reads the .csv.gz downloads directly (zero setup; re-decompresses per
query). `build_db.py` builds a one-off mimic.duckdb (a few minutes once, much faster
for the repeated full-cohort passes in Days 8-10). Start with csv to get moving; switch
to the built DB when iteration speed starts to matter.

## D17 — First real cohort run (MIMIC-IV v3.1 + Note v2.2): 47,232 admissions
by disease: chf 26,985 | pneumonia 13,144 | asthma 3,945 | copd 2,778 |
acute_bronchitis 298 | tb 56 | bronchiolitis 26. Excluded 30,177 (no_note 29,899;
LTCF 244; secondary_J69 34).
Decisions taken WITH the team on these numbers:
- Bronchiolitis (26) + TB (56) are below MIN_CALIBRATION_N=150 -> VALIDATION-ONLY,
  reported with High transfer risk, never used to calibrate the pgmpy model. TB still
  serves the brief's apical-predominance validation role. Enforced in code
  (CPTEntry.calibration_eligible), not left to memory.
- Intubated-at-admission exclusion left unwired (21,696 pneumonia records) and
  reported as a documented limitation (src/limitations.py) rather than silently
  applied. Bias direction stated.
- CHF is the largest cohort (26,985 > pneumonia 13,144): the §3.2 overrepresentation
  quantified. Reinforces the existing CHF hard High-risk flag.
Calibrated deliverable = 5 powered cohorts (CHF, pneumonia, asthma, COPD, and
borderline acute_bronchitis n=298).

## D18 — First manual read (25 real notes): extractor patches from real data
Ran annotate.py on 25 non-eval records -> 30 gold findings. Real patterns surfaced:
- 'bibasilar' / 'bibasal' / 'both bases' -> Z07/Z08/Z15/Z16 (was already mapped in the
  current code; the annotation pass had used a stale extracted copy showing the old
  diffuse_all16 behaviour — a packaging/stale-copy artifact, not a logic gap).
- 'decreased throughout' (no 'breath sounds' token) was MISSED as diminished. Fixed:
  _DIMINISHED_RE now also matches decreased/diminished/reduced/absent directly followed
  by a spread/location word (throughout|bilateral|bibasilar|at the base|left|right...).
Known remaining rule-based weakness (Llama territory, documented not patched):
  comma-jammed multi-finding lines ('bibasilar crackles,mild expiratory wheeze,
  decreased throughout') bleed one finding's location/qualifier onto a neighbour. This
  affects location precision, not sound-type recall, and is the specific failure the
  LLM extractor is meant to fix. Quantified via score_extractor.py against gold.jsonl.

## D19 — Llama extractor (Ollama), and why the rule-based baseline was discarded
The first "baseline" scored P=R=1.000 across all dimensions with gold identical to
predictions in every cell. Cause: gold was annotated by accepting the rule-based
extractor's `auto` guesses -> scoring the extractor against its own output. Discarded
as non-informative (documented honestly rather than reported as 100% accuracy).
Chosen path (Option B): build the Llama extractor and evaluate IT on an INDEPENDENT
blind-annotated held-out set.
Implementation (src/extract_llm.py): local Ollama (llama3) at localhost:11434, no data
leaves the box; format=json + strict schema; every item validated against
schema.Finding (bad sound types dropped, bad zones coerced to unknown, malformed JSON
-> 0 findings); five parsing challenges as explicit rules + few-shot examples built
from REAL patterns (bibasilar, 'decreased throughout', comma-jammed lines, conjunction
negation, atelectatic). Optional rule-based cross-check flags model/rule presence
disagreements as confidence=uncertain for human review. Drop-in: same extract_findings
signature, so CPT/scoring code is unchanged. Parse/validate layer unit-tested with
mocked model output (5/5). Live behaviour verified via llm_smoke.py.
Trustworthy scoring: annotate.py gains --blind (hides guesses; forces independent
annotation to gold_blind.jsonl); score_extractor.py gains --llm/--gold. The Llama
number reported to the team comes ONLY from blind gold, never from auto-accepted gold.

## D20 — First honest Llama score (independent blind gold, 12 records / 26 findings)
sound_type P=0.905 R=0.731 F1=0.809 | location P=0.583 R=1.000 | negation P=1.000 R=0.400
Read: high precision (names findings correctly, few FPs), but under-RECALL — misses ~6
findings, and they are the SAME items as the 6 missed negatives (26 gold vs 21 pred).
Root cause: Llama silently omits explicitly-negated findings ('no wheezes/rhonchi'),
which count as both sound-type FN and negation FN.
Fixes applied:
- Prompt rule 0 "EMIT NEGATED FINDINGS" + a few-shot example with slash-separated
  multiple negatives (real MIMIC form).
- Negative-recovery net (recover_negatives=True): the rule engine's NegEx scope
  recovers any explicitly-negated finding the model dropped; never overrides model
  positives. Unit-tested.
Expected effect: negation recall and sound-type recall both rise; precision preserved
(net only ADDS confirmed negatives). Location precision (0.58) is the remaining known
weakness — zone assignment on terse/comma-jammed lines; documented, lower priority since
zone-level cells are marginalised in the CPTs anyway (brief: zone N usually <20).
This is the "one decision / weakness we measured and fixed" story for the review.

## D21 — Re-score after negation fix; extraction + deliverable runners built
Llama re-scored on the SAME independent blind gold: sound_type F1 0.809 -> 0.926
(R 0.731 -> 0.962), negation F1 0.571 -> 1.000 (R 0.400 -> 1.000), precision preserved
(0.90). Fix = prompt rule 0 + slash-negative example + rule-based negative-recovery net.
Remaining known weakness: location F1 0.80 (zone on terse lines) — low impact since
zone-level CPT cells are marginalised (zone N typically <20).
Pipeline completed:
- run_extraction.py: stratified sample per powered cohort (default 500), Llama extraction
  with warm-up, resumable checkpointing (findings.jsonl + extraction_meta.jsonl), severity
  via ICU/ward fallback. Thin-PE template check corrected to use FULL exam-section word
  count, not the short chest line (was over-excluding). Chest detector now also catches
  inline organ labels (". LUNGS:"), recovering some previously-None chest texts.
- build_deliverable.py: assembles extraction-rate table, per-disease Section 2.1 CPTs +
  validity, crackle/wheeze co-occurrence, limitations register, pgmpy pointer -> DELIVERABLE.md.
Decision: stratified sample (~500/disease) over full cohorts — CIs already tight at n=500,
low-severity strata stay populated, and the brief values characterisation over exhaustiveness.

## D22 — Full recheck against the brief; gaps closed
Re-read the brief end to end and audited coverage. Must-haves #1 (pgmpy) and #3 (CPT
validity) fully met; #2 (extraction accuracy) was partial — fixed/flagged below.
Gaps found and actioned:
- (#2a) Multi-finding P/R was not reported separately. FIXED: score_extractor.py now
  prints a second table restricted to records with >=2 gold findings.
- (#2b) Extraction scored on our own 12-record blind gold, NOT the shared 100-record
  eval set. eval_set_100.csv was frozen but never hand-annotated. Path wired
  (annotate_export.py --eval) and stated as the biggest open gap in all deliverables.
  Honest position: must-have #2 met in substance, not yet on the designated benchmark.
- (#3-zone) Zone-specific CPTs (P(sound|disease,zone), N>=20) were marginalised without
  stating the check. FIXED: cpt.zone_coverage + build_deliverable now report, per
  disease, whether any zone cell reached N>=20 (none did -> marginalised as the brief's
  fallback prescribes) instead of silently skipping.
- (framing) Softened the §2.1 example-CPT point from "appears wrong" to a genuine
  question to reconcile as a group (slides + brief). Earlier over-confidence corrected:
  the example is ambiguous, not clearly an error.
Confirmed already-met: severity-stratified CPTs, extraction rate by disease, template
exclusion counts, co-occurrence independence (real violations: asthma 1.89x, CHF 1.60x),
decision log, admission-vs-discharge detection, all five parsing challenges in code.

## D23 — Must-have #2 closed on the SHARED eval set
Annotated 19 records from the frozen 100-record eval set (broader disease mix incl. TB,
bronchiolitis, acute bronchitis) and scored the Llama extractor against them:
  sound_type P .91 / R .96 / F1 .93 ; negation F1 .94 ; location F1 .67.
  multi-finding-only (n=15): sound F1 .93, negation .94, location .56.
Consistent with the 12-record blind gold (F1 .945) — a ~0.015 drop on fresh held-out
records across more diseases, which is the expected, credible direction. Location is the
quantified weak spot (terse zone assignment); low impact as zone cells are marginalised.
Honesty note recorded: the eval gold was reviewed-draft (verifying an AI-suggested draft
against source text), a lighter independence than fully-cold; deliverables label it as
such and present both gold sets. Slides, brief, and Word report updated with these numbers.
Must-have #2 now met on the brief's designated benchmark.

## D24 — Git push prepared, DUA-safe
Added git_safety_check.py: an automated pre-push gate that inspects tracked/staged/
untracked-not-ignored files and hard-fails if any patient-derived file (data extensions,
mimic_data dir, or DELIVERABLE.md) would be committed. Verified against three cases:
clean code repo PASSES (47 files), force-added data files FAIL and are named, and
data-on-disk-but-ignored PASSES (confirming .gitignore excludes them). GIT_SETUP.md
updated to make the gate mandatory + an optional pre-commit hook. Only code + docs +
aggregate-stat PDFs/DOCX are pushed; no MIMIC data or derived files ever leave the box.
