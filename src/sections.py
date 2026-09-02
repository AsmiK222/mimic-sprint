"""
Section detection for MIMIC-IV-Note discharge summaries.

Parsing Challenge 2 — "the most important parsing distinction in the sprint. Get
this wrong and all your CPTs are wrong in the same direction." We must pair
ADMISSION-exam findings with the admission diagnosis, never discharge/interval
findings (a day-5-of-antibiotics exam biases P(crackle|disease) downward).

Strategy (brief Section 4.1: "Section detection first"):
  1. Split the note on known top-level headers to get clean section bodies.
  2. Classify every physical-exam section as admission / discharge / interval, by
     EXPLICIT label first, then by POSITION relative to the "Pertinent Results /
     Brief Hospital Course" boundary and the discharge block.
  3. Expose get_admission_exam() -> the one section whose findings are CPT-eligible,
     with a confidence tag (explicit_label vs positional_heuristic) and a reason.
  4. Report admission_exam_found so the deliverable can state, per disease cohort,
     the fraction of records with an identifiable admission exam (brief requires it).

NOTE: validated here on SYNTHETIC MIMIC-style notes only (see tests/). Real header
variants must be sampled from real notes during the Day 1-2 manual read; add any
missing labels to KNOWN_HEADERS / _ADM_LABELS / _DIS_LABELS then.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import List, Optional

# Top-level section headers seen in MIMIC-IV discharge summaries. Used only to cut
# section boundaries — organ sub-labels (LUNGS:, CHEST:) are handled separately.
KNOWN_HEADERS = [
    "chief complaint", "major surgical or invasive procedure",
    "history of present illness", "hpi", "past medical history", "pmh",
    "social history", "family history", "review of systems",
    "physical examination on admission", "physical exam on admission",
    "admission physical exam", "admission physical examination",
    "physical examination on discharge", "physical exam on discharge",
    "discharge physical exam", "discharge physical examination",
    "physical examination", "physical exam", "exam on admission", "exam",
    "pertinent results", "brief hospital course", "hospital course",
    "medications on admission", "discharge medications", "discharge disposition",
    "discharge diagnosis", "discharge condition", "discharge instructions",
    "followup instructions", "allergies", "attending", "service",
]
# longest-first so "physical exam on admission" wins over "physical exam"
_HEADER_RE = re.compile(
    r"(?im)^[ \t]*(" + "|".join(sorted((re.escape(h) for h in KNOWN_HEADERS),
                                       key=len, reverse=True)) + r")[ \t]*:",
)

_PE_LABEL = re.compile(r"physical\s+exam(?:ination)?|(?:^|\b)pe\b|^exam", re.I)
_ADM_LABEL = re.compile(r"admission|on\s+admission|h&p|history\s+and\s+physical", re.I)
_DIS_LABEL = re.compile(r"discharge|on\s+discharge", re.I)

# boundaries that mark "we are past the admission exam"
_COURSE_BOUNDARY = re.compile(r"(?im)^[ \t]*(pertinent results|brief hospital course|hospital course)[ \t]*:")
_DISCHARGE_BLOCK = re.compile(r"(?im)^[ \t]*(discharge (?:medications|disposition|diagnosis|condition|instructions))[ \t]*:")

# organ sub-labels inside a PE body, for isolating the chest/lung finding text
_CHEST_LABEL = re.compile(r"(?im)(?:^|[.;]\s+)[ \t]*(lungs?|chest|pulmonary|resp(?:iratory)?|cv\s*/\s*resp)[ \t]*:")
_ORGAN_LABEL = re.compile(
    r"(?im)(?:^|[.;]\s+)[ \t]*(gen(?:eral)?|vs|vitals?|heent|neck|card(?:iac|iovascular)?|cv|cor|"
    r"abd(?:omen)?|ext(?:remities)?|neuro(?:logic)?|skin|back|gu|rectal|psych|lymph|"
    r"lungs?|chest|pulmonary|resp(?:iratory)?)[ \t]*:")


@dataclass
class Section:
    label: str          # raw header text
    kind: str           # 'admission_exam' | 'discharge' | 'interval' | 'other'
    start: int
    end: int
    body: str
    confidence: str = "explicit_label"   # explicit_label | positional_heuristic | ambiguous
    reason: str = ""


def _headers(text: str):
    """Yield (start, end_of_header, raw_label) for every known top-level header."""
    return [(m.start(), m.end(), m.group(1)) for m in _HEADER_RE.finditer(text)]


def detect_sections(text: str) -> List[Section]:
    hs = _headers(text)
    if not hs:
        return []
    course_m = _COURSE_BOUNDARY.search(text)
    course_off = course_m.start() if course_m else len(text)
    disch_m = _DISCHARGE_BLOCK.search(text)
    disch_off = disch_m.start() if disch_m else len(text)

    sections: List[Section] = []
    for i, (hstart, hend, label) in enumerate(hs):
        bstart = hend
        bend = hs[i + 1][0] if i + 1 < len(hs) else len(text)
        body = text[bstart:bend].strip()

        if not _PE_LABEL.search(label):
            sections.append(Section(label, "other", hstart, bend, body))
            continue

        # it's a physical-exam section — classify it
        if _ADM_LABEL.search(label):
            sections.append(Section(label, "admission_exam", hstart, bend, body,
                                    "explicit_label", "header names admission"))
        elif _DIS_LABEL.search(label):
            sections.append(Section(label, "discharge", hstart, bend, body,
                                    "explicit_label", "header names discharge"))
        else:
            # unlabeled 'Physical Exam:' — decide by position
            if hstart < course_off:
                sections.append(Section(label, "admission_exam", hstart, bend, body,
                                        "positional_heuristic",
                                        "unlabeled PE before course/results boundary"))
            elif hstart >= disch_off:
                sections.append(Section(label, "discharge", hstart, bend, body,
                                        "positional_heuristic",
                                        "unlabeled PE within discharge block"))
            else:
                sections.append(Section(label, "interval", hstart, bend, body,
                                        "positional_heuristic",
                                        "unlabeled PE between course boundary and discharge block"))
    return sections


def get_admission_exam(text: str) -> Optional[Section]:
    """Return the single CPT-eligible admission exam section, or None if none found.
    Prefers an explicitly-labelled admission exam; else the earliest unlabeled PE
    before the course boundary."""
    secs = [s for s in detect_sections(text) if s.kind == "admission_exam"]
    if not secs:
        return None
    explicit = [s for s in secs if s.confidence == "explicit_label"]
    pool = explicit if explicit else secs
    return min(pool, key=lambda s: s.start)


def get_chest_text(section: Section) -> Optional[str]:
    """Isolate the chest/lung finding text from a PE section body."""
    m = _CHEST_LABEL.search(section.body)
    if not m:
        return None
    start = m.end()
    nxt = _ORGAN_LABEL.search(section.body, start)
    end = nxt.start() if nxt else len(section.body)
    return section.body[start:end].strip(" :\n\t")


def admission_exam_found(text: str) -> bool:
    """For the per-cohort 'fraction with identifiable admission exam' statistic."""
    return get_admission_exam(text) is not None
