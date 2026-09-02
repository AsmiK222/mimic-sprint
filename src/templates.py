"""
Template-propagation detection — Parsing Challenge 1.

Two failure modes, both bias P(finding|disease):
  (a) Physical-exam text copied forward unchanged across notes for one admission ->
      one exam counted as many. Detect via exact-body repetition per hadm_id.
  (b) 'lungs clear to auscultation bilaterally' as default template text in a record
      with CONFIRMED SEVERE disease (APACHE>=15) -> systematic UNDERcount of
      crackles. Also: physical-exam sections under 20 words.

Flagged records get confidence=template_excluded and are dropped from CPT numerators;
the brief requires reporting exclusion counts by disease category.

All logic here is data-independent and unit-tested on synthetic notes.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import List, Optional

_CTAB = re.compile(r"clear\s+to\s+auscultation(?:\s+bilaterally)?|\bctab?\b|lungs?\s+(?:are\s+)?clear",
                   re.I)
_WORD = re.compile(r"\w+")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


@dataclass
class TemplateFlag:
    forward_copied: bool = False
    ctab_in_severe: bool = False
    thin_pe: bool = False
    reason: str = ""

    @property
    def excluded(self) -> bool:
        return self.forward_copied or self.ctab_in_severe or self.thin_pe


def flag_admission_exam(
    chest_text: str,
    *,
    apache: Optional[float] = None,
    other_note_bodies: Optional[List[str]] = None,
    min_words: int = 20,
) -> TemplateFlag:
    """
    chest_text        : the isolated admission chest/lung text
    apache            : APACHE II score if available (severity)
    other_note_bodies : same-admission later-note chest texts, to detect forward-copy
    """
    flag = TemplateFlag()
    reasons = []

    n_words = len(_WORD.findall(chest_text or ""))
    if n_words < min_words:
        flag.thin_pe = True
        reasons.append(f"PE chest text under {min_words} words (n={n_words})")

    if apache is not None and apache >= 15 and _CTAB.search(chest_text or ""):
        flag.ctab_in_severe = True
        reasons.append("'clear to auscultation' in APACHE>=15 record (template default)")

    if other_note_bodies:
        target = _norm(chest_text or "")
        if target and any(_norm(b) == target for b in other_note_bodies):
            flag.forward_copied = True
            reasons.append("chest text identical to a later same-admission note (forward-copied)")

    flag.reason = "; ".join(reasons)
    return flag


def exclusion_summary(flags_by_disease: dict[str, List[TemplateFlag]]) -> str:
    """Render template-exclusion counts by disease (a should-have deliverable)."""
    lines = ["template exclusions by disease (excluded / total):"]
    for disease, flags in sorted(flags_by_disease.items()):
        excl = sum(1 for f in flags if f.excluded)
        fc = sum(1 for f in flags if f.forward_copied)
        ct = sum(1 for f in flags if f.ctab_in_severe)
        tp = sum(1 for f in flags if f.thin_pe)
        lines.append(f"  {disease:<20} {excl:>4}/{len(flags):<5} "
                     f"(forward_copied={fc}, ctab_severe={ct}, thin_pe={tp})")
    return "\n".join(lines)
