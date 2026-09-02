# TreBle Respire — Layer 3 CPT Deliverable

Conditional probabilities P(sound | disease) extracted from MIMIC-IV admission
exams via a local-Llama pipeline, with validity characterisation. Calibration
uses the LOW-SEVERITY stratum (transfer-safe for Indian primary care). Disease
priors are NOT taken from MIMIC (brief §1).

## Extraction statistics by disease

| disease | sampled | admission exam found | chest text found | template-excluded |
|---|---|---|---|---|
| acute_bronchitis | 283 | 274/283 | 204/283 (72%) | 0 |
| asthma_exacerbation | 500 | 478/500 | 287/500 (57%) | 2 |
| chf_pulm_oedema | 500 | 482/500 | 368/500 (74%) | 0 |
| copd_exacerbation | 500 | 487/500 | 350/500 (70%) | 1 |
| pneumonia | 500 | 483/500 | 355/500 (71%) | 0 |

## acute_bronchitis

```
disease          : acute_bronchitis
sound_type       : crackle
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.21   [95% CI: 0.16-0.28, N=200]
p_present_low_sev: 0.21   [95% CI: 0.16-0.27, N=187]   # ward/APACHE<10
p_present_high_sev:0.31   [95% CI: 0.13-0.58, N=13]  <-- N<20   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+1pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=98%, uncertain_excluded=0)
transfer_risk    : Low — stable N, small severity bias, good documentation
                   calibrate with the LOW-SEVERITY stratum (0.21), not pooled (0.21).
```

```
disease          : acute_bronchitis
sound_type       : wheeze
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.32   [95% CI: 0.26-0.39, N=200]
p_present_low_sev: 0.34   [95% CI: 0.27-0.41, N=187]   # ward/APACHE<10
p_present_high_sev:0.08   [95% CI: 0.01-0.33, N=13]  <-- N<20   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-2pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=98%, uncertain_excluded=1)
transfer_risk    : Low — stable N, small severity bias, good documentation
                   calibrate with the LOW-SEVERITY stratum (0.34), not pooled (0.32).
```

```
disease          : acute_bronchitis
sound_type       : rhonchi
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.23   [95% CI: 0.18-0.29, N=200]
p_present_low_sev: 0.23   [95% CI: 0.18-0.30, N=187]   # ward/APACHE<10
p_present_high_sev:0.23   [95% CI: 0.08-0.50, N=13]  <-- N<20   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+0pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=98%, uncertain_excluded=0)
transfer_risk    : Low — stable N, small severity bias, good documentation
                   calibrate with the LOW-SEVERITY stratum (0.23), not pooled (0.23).
```

```
disease          : acute_bronchitis
sound_type       : diminished
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.15   [95% CI: 0.11-0.21, N=200]
p_present_low_sev: 0.16   [95% CI: 0.11-0.21, N=187]   # ward/APACHE<10
p_present_high_sev:0.08   [95% CI: 0.01-0.33, N=13]  <-- N<20   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-1pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=98%, uncertain_excluded=0)
transfer_risk    : Low — stable N, small severity bias, good documentation
                   calibrate with the LOW-SEVERITY stratum (0.16), not pooled (0.15).
```

```
co-occurrence   : acute_bronchitis  P(crackle AND wheeze | disease)
  empirical     : 0.060   (N=200)
  independent   : 0.069   = P(crackle)=0.215 x P(wheeze)=0.320
  ratio         : 0.87x
  verdict       : holds approximately
```

## asthma_exacerbation

```
disease          : asthma_exacerbation
sound_type       : crackle
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.05   [95% CI: 0.03-0.08, N=266]
p_present_low_sev: 0.04   [95% CI: 0.02-0.08, N=238]   # ward/APACHE<10
p_present_high_sev:0.11   [95% CI: 0.04-0.27, N=28]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+1pp pooled vs low-severity)
documentation_bias: moderate  (template_excluded=1, extraction_rate=93%, uncertain_excluded=0)
transfer_risk    : Medium — moderate documentation bias
                   calibrate with the LOW-SEVERITY stratum (0.04), not pooled (0.05).
```

```
disease          : asthma_exacerbation
sound_type       : wheeze
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.41   [95% CI: 0.35-0.47, N=266]
p_present_low_sev: 0.39   [95% CI: 0.33-0.45, N=238]   # ward/APACHE<10
p_present_high_sev:0.54   [95% CI: 0.36-0.70, N=28]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+2pp pooled vs low-severity)
documentation_bias: moderate  (template_excluded=1, extraction_rate=93%, uncertain_excluded=0)
transfer_risk    : Medium — moderate documentation bias
                   calibrate with the LOW-SEVERITY stratum (0.39), not pooled (0.41).
```

```
disease          : asthma_exacerbation
sound_type       : rhonchi
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.06   [95% CI: 0.04-0.10, N=266]
p_present_low_sev: 0.05   [95% CI: 0.03-0.09, N=238]   # ward/APACHE<10
p_present_high_sev:0.11   [95% CI: 0.04-0.27, N=28]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+1pp pooled vs low-severity)
documentation_bias: moderate  (template_excluded=1, extraction_rate=93%, uncertain_excluded=0)
transfer_risk    : Medium — moderate documentation bias
                   calibrate with the LOW-SEVERITY stratum (0.05), not pooled (0.06).
```

```
disease          : asthma_exacerbation
sound_type       : diminished
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.14   [95% CI: 0.11-0.19, N=266]
p_present_low_sev: 0.12   [95% CI: 0.09-0.17, N=238]   # ward/APACHE<10
p_present_high_sev:0.32   [95% CI: 0.18-0.51, N=28]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+2pp pooled vs low-severity)
documentation_bias: moderate  (template_excluded=1, extraction_rate=93%, uncertain_excluded=0)
transfer_risk    : Medium — moderate documentation bias
                   calibrate with the LOW-SEVERITY stratum (0.12), not pooled (0.14).
```

```
co-occurrence   : asthma_exacerbation  P(crackle AND wheeze | disease)
  empirical     : 0.038   (N=266)
  independent   : 0.020   = P(crackle)=0.049 x P(wheeze)=0.406
  ratio         : 1.89x
  verdict       : VIOLATED — empirical co-occurrence exceeds independence; Noisy-OR will be overconfident
```

## chf_pulm_oedema

```
disease          : chf_pulm_oedema
sound_type       : crackle
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.32   [95% CI: 0.27-0.37, N=352]
p_present_low_sev: 0.30   [95% CI: 0.25-0.36, N=244]   # ward/APACHE<10
p_present_high_sev:0.37   [95% CI: 0.29-0.46, N=108]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+2pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=96%, uncertain_excluded=0)
transfer_risk    : High — CHF overrepresented in MIMIC vs Indian primary care (prior context wrong)
                   calibrate with the LOW-SEVERITY stratum (0.30), not pooled (0.32).
```

```
disease          : chf_pulm_oedema
sound_type       : wheeze
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.09   [95% CI: 0.07-0.13, N=352]
p_present_low_sev: 0.10   [95% CI: 0.07-0.15, N=244]   # ward/APACHE<10
p_present_high_sev:0.07   [95% CI: 0.04-0.14, N=108]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-1pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=96%, uncertain_excluded=1)
transfer_risk    : High — CHF overrepresented in MIMIC vs Indian primary care (prior context wrong)
                   calibrate with the LOW-SEVERITY stratum (0.10), not pooled (0.09).
```

```
disease          : chf_pulm_oedema
sound_type       : rhonchi
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.03   [95% CI: 0.02-0.06, N=352]
p_present_low_sev: 0.04   [95% CI: 0.02-0.07, N=244]   # ward/APACHE<10
p_present_high_sev:0.03   [95% CI: 0.01-0.08, N=108]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-0pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=96%, uncertain_excluded=1)
transfer_risk    : High — CHF overrepresented in MIMIC vs Indian primary care (prior context wrong)
                   calibrate with the LOW-SEVERITY stratum (0.04), not pooled (0.03).
```

```
disease          : chf_pulm_oedema
sound_type       : diminished
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.18   [95% CI: 0.15-0.23, N=352]
p_present_low_sev: 0.18   [95% CI: 0.14-0.24, N=244]   # ward/APACHE<10
p_present_high_sev:0.19   [95% CI: 0.12-0.27, N=108]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+0pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=96%, uncertain_excluded=0)
transfer_risk    : High — CHF overrepresented in MIMIC vs Indian primary care (prior context wrong)
                   calibrate with the LOW-SEVERITY stratum (0.18), not pooled (0.18).
```

```
co-occurrence   : chf_pulm_oedema  P(crackle AND wheeze | disease)
  empirical     : 0.048   (N=352)
  independent   : 0.030   = P(crackle)=0.321 x P(wheeze)=0.094
  ratio         : 1.60x
  verdict       : VIOLATED — empirical co-occurrence exceeds independence; Noisy-OR will be overconfident
```

## copd_exacerbation

```
disease          : copd_exacerbation
sound_type       : crackle
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.13   [95% CI: 0.10-0.17, N=344]
p_present_low_sev: 0.14   [95% CI: 0.10-0.18, N=274]   # ward/APACHE<10
p_present_high_sev:0.11   [95% CI: 0.06-0.21, N=70]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-0pp pooled vs low-severity)
documentation_bias: moderate  (template_excluded=1, extraction_rate=98%, uncertain_excluded=0)
transfer_risk    : Medium — moderate documentation bias
                   calibrate with the LOW-SEVERITY stratum (0.14), not pooled (0.13).
```

```
disease          : copd_exacerbation
sound_type       : wheeze
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.65   [95% CI: 0.59-0.69, N=344]
p_present_low_sev: 0.65   [95% CI: 0.59-0.70, N=274]   # ward/APACHE<10
p_present_high_sev:0.64   [95% CI: 0.53-0.74, N=70]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-0pp pooled vs low-severity)
documentation_bias: moderate  (template_excluded=1, extraction_rate=98%, uncertain_excluded=2)
transfer_risk    : Medium — moderate documentation bias
                   calibrate with the LOW-SEVERITY stratum (0.65), not pooled (0.65).
```

```
disease          : copd_exacerbation
sound_type       : rhonchi
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.14   [95% CI: 0.11-0.18, N=344]
p_present_low_sev: 0.14   [95% CI: 0.10-0.18, N=274]   # ward/APACHE<10
p_present_high_sev:0.16   [95% CI: 0.09-0.26, N=70]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+0pp pooled vs low-severity)
documentation_bias: moderate  (template_excluded=1, extraction_rate=98%, uncertain_excluded=0)
transfer_risk    : Medium — moderate documentation bias
                   calibrate with the LOW-SEVERITY stratum (0.14), not pooled (0.14).
```

```
disease          : copd_exacerbation
sound_type       : diminished
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.34   [95% CI: 0.29-0.39, N=344]
p_present_low_sev: 0.34   [95% CI: 0.28-0.39, N=274]   # ward/APACHE<10
p_present_high_sev:0.34   [95% CI: 0.24-0.46, N=70]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (+0pp pooled vs low-severity)
documentation_bias: moderate  (template_excluded=1, extraction_rate=98%, uncertain_excluded=0)
transfer_risk    : Medium — moderate documentation bias
                   calibrate with the LOW-SEVERITY stratum (0.34), not pooled (0.34).
```

```
co-occurrence   : copd_exacerbation  P(crackle AND wheeze | disease)
  empirical     : 0.093   (N=344)
  independent   : 0.084   = P(crackle)=0.131 x P(wheeze)=0.645
  ratio         : 1.10x
  verdict       : holds approximately
```

## pneumonia

```
disease          : pneumonia
sound_type       : crackle
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.32   [95% CI: 0.27-0.37, N=342]
p_present_low_sev: 0.36   [95% CI: 0.29-0.42, N=208]   # ward/APACHE<10
p_present_high_sev:0.27   [95% CI: 0.20-0.35, N=134]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-3pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=96%, uncertain_excluded=1)
transfer_risk    : Low — stable N, small severity bias, good documentation
                   calibrate with the LOW-SEVERITY stratum (0.36), not pooled (0.32).
```

```
disease          : pneumonia
sound_type       : wheeze
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.18   [95% CI: 0.14-0.22, N=342]
p_present_low_sev: 0.19   [95% CI: 0.14-0.25, N=208]   # ward/APACHE<10
p_present_high_sev:0.16   [95% CI: 0.10-0.23, N=134]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-1pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=96%, uncertain_excluded=0)
transfer_risk    : Low — stable N, small severity bias, good documentation
                   calibrate with the LOW-SEVERITY stratum (0.19), not pooled (0.18).
```

```
disease          : pneumonia
sound_type       : rhonchi
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.18   [95% CI: 0.15-0.23, N=342]
p_present_low_sev: 0.22   [95% CI: 0.17-0.28, N=208]   # ward/APACHE<10
p_present_high_sev:0.13   [95% CI: 0.09-0.20, N=134]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-3pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=96%, uncertain_excluded=0)
transfer_risk    : Low — stable N, small severity bias, good documentation
                   calibrate with the LOW-SEVERITY stratum (0.22), not pooled (0.18).
```

```
disease          : pneumonia
sound_type       : diminished
zone             : bilateral/marginalised (zone-level N insufficient)

p_present_pooled : 0.24   [95% CI: 0.20-0.29, N=342]
p_present_low_sev: 0.25   [95% CI: 0.20-0.31, N=208]   # ward/APACHE<10
p_present_high_sev:0.22   [95% CI: 0.16-0.30, N=134]   # ICU/APACHE>=15

# Validity assessment
severity_bias    : small  (-1pp pooled vs low-severity)
documentation_bias: low  (template_excluded=0, extraction_rate=96%, uncertain_excluded=1)
transfer_risk    : Low — stable N, small severity bias, good documentation
                   calibrate with the LOW-SEVERITY stratum (0.25), not pooled (0.24).
```

```
co-occurrence   : pneumonia  P(crackle AND wheeze | disease)
  empirical     : 0.044   (N=342)
  independent   : 0.056   = P(crackle)=0.322 x P(wheeze)=0.175
  ratio         : 0.78x
  verdict       : holds approximately
```

## Known limitations

```
KNOWN LIMITATIONS (from the real cohort run)

[HIGH] thin_disease_cohorts
  Bronchiolitis (n=26) and TB (n=56) are below the calibration threshold (MIN_CALIBRATION_N=150). Their 15-record eval draws overlap heavily with the compute set, so reported precision there is optimistic and any CPT rests on ~10-40 records with very wide Wilson CIs. These are VALIDATION-ONLY: reported with High transfer risk, never used to calibrate the pgmpy model. Calibrated CPTs come from the five adequately-powered cohorts (CHF, pneumonia, asthma, COPD, and — borderline — acute bronchitis at n=298).

[HIGH] chf_overrepresentation_quantified
  CHF is the LARGEST cohort at 26,985 admissions — larger than pneumonia (13,144). This quantifies the brief §3.2 concern: CHF is over-represented in a US tertiary ICU relative to Indian primary care. CHF conditional probabilities may be well estimated but the PRIOR CONTEXT is wrong; all CHF CPTs are hard-flagged High transfer risk.

[MEDIUM] intubated_at_admission_unfiltered
  The 'intubated at admission' pneumonia exclusion (brief Component 1) was NOT applied: 21,696 pneumonia admissions passed through unfiltered because no ventilation proxy is wired. Direction of bias: intubated patients cannot be auscultated normally and their exams skew toward diminished/absent breath sounds, so P(crackle|pneumonia) is biased slightly DOWN and P(diminished|pneumonia) slightly UP. Reported as a known limitation per team decision; can be closed later with an ICU procedureevents/chartevents proxy.

[LOW] missing_discharge_notes
  29,899 admissions with a qualifying respiratory diagnosis were excluded for having no discharge summary. This is expected — MIMIC-IV-Note is a subset of all hospital admissions, not a bug. It is the documentation-completeness context for the extraction-rate statistics.
```

## pgmpy integration

Sanity checks pass in `bn/consolidation_demo.py` (P(focal crackle|consolidation)=0.70, P(bilateral wheeze|obstruction)=0.65, antibiotics posterior spread 0.75 — evidence-driven, not flat). Replace the placeholder acoustic CPTs with the low-severity cells above via `cpt.to_tabular_cpd`.
