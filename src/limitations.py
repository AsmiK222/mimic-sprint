"""
Known-limitations register (brief: "Rigorous thinking ... with documented reasoning").

These are decisions made ON REAL DATA (first cohort run, 47,232 admissions) that must
appear verbatim in the deliverable rather than living in someone's memory. Each has a
number attached so the comparison session can weigh it.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class Limitation:
    key: str
    severity: str        # 'high' | 'medium' | 'low'
    statement: str


# Populated from the real cohort run on MIMIC-IV v3.1 + MIMIC-IV-Note v2.2.
REGISTERED = [
    Limitation(
        "intubated_at_admission_unfiltered", "medium",
        "The 'intubated at admission' pneumonia exclusion (brief Component 1) was NOT "
        "applied: 21,696 pneumonia admissions passed through unfiltered because no "
        "ventilation proxy is wired. Direction of bias: intubated patients cannot be "
        "auscultated normally and their exams skew toward diminished/absent breath "
        "sounds, so P(crackle|pneumonia) is biased slightly DOWN and P(diminished|"
        "pneumonia) slightly UP. Reported as a known limitation per team decision; "
        "can be closed later with an ICU procedureevents/chartevents proxy.",
    ),
    Limitation(
        "thin_disease_cohorts", "high",
        "Bronchiolitis (n=26) and TB (n=56) are below the calibration threshold "
        "(MIN_CALIBRATION_N=150). Their 15-record eval draws overlap heavily with the "
        "compute set, so reported precision there is optimistic and any CPT rests on "
        "~10-40 records with very wide Wilson CIs. These are VALIDATION-ONLY: reported "
        "with High transfer risk, never used to calibrate the pgmpy model. Calibrated "
        "CPTs come from the five adequately-powered cohorts (CHF, pneumonia, asthma, "
        "COPD, and — borderline — acute bronchitis at n=298).",
    ),
    Limitation(
        "chf_overrepresentation_quantified", "high",
        "CHF is the LARGEST cohort at 26,985 admissions — larger than pneumonia "
        "(13,144). This quantifies the brief §3.2 concern: CHF is over-represented in a "
        "US tertiary ICU relative to Indian primary care. CHF conditional probabilities "
        "may be well estimated but the PRIOR CONTEXT is wrong; all CHF CPTs are hard-"
        "flagged High transfer risk.",
    ),
    Limitation(
        "missing_discharge_notes", "low",
        "29,899 admissions with a qualifying respiratory diagnosis were excluded for "
        "having no discharge summary. This is expected — MIMIC-IV-Note is a subset of "
        "all hospital admissions, not a bug. It is the documentation-completeness "
        "context for the extraction-rate statistics.",
    ),
]


def render() -> str:
    order = {"high": 0, "medium": 1, "low": 2}
    lines = ["KNOWN LIMITATIONS (from the real cohort run)"]
    for lim in sorted(REGISTERED, key=lambda x: order[x.severity]):
        lines.append(f"\n[{lim.severity.upper()}] {lim.key}")
        lines.append("  " + lim.statement.replace("  ", " "))
    return "\n".join(lines)


if __name__ == "__main__":
    print(render())
