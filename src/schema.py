"""
Shared structured finding record — the audit contract for all tracks.

This is the exact schema from the brief (Section 2.2, "Shared output schema").
The internal pipeline may use any representation; this is what gets audited
against the shared 100-record held-out set and compared across tracks.

Nothing here depends on MIMIC data — it is the interface, testable today.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Optional

# Controlled vocabularies -----------------------------------------------------

SOUND_TYPES = {
    "crackle", "fine_crackle", "coarse_crackle",
    "wheeze", "rhonchi", "diminished", "bronchial",
    "stridor", "clear", "pleural_rub",
}

# confidence field is a small controlled set (brief Section 2.2)
CONFIDENCE = {"high", "uncertain", "template_excluded"}

# source_section field (brief Parsing Challenge 2 — the single most important
# distinction in the sprint)
SOURCE_SECTION = {"admission_exam", "interval", "discharge", "unknown"}


@dataclass
class Finding:
    hadm_id: str            # MIMIC admission id
    subject_id: str         # MIMIC patient id
    disease_category: str   # 'pneumonia' | 'copd_exacerbation' | ...
    sound_type: str         # crackle | wheeze | rhonchi | diminished | ...
    present: bool           # True = present, False = explicitly negated
    confidence: str         # high | uncertain | template_excluded
    source_section: str     # admission_exam | interval | discharge | unknown
    qualifier: Optional[str] = None   # fine|coarse|inspiratory|expiratory|atelectatic|null
    zone: str = "unknown"             # Z01-Z16 | bilateral | unknown
    # --- provenance (not part of the audited contract, kept for the decision log) ---
    raw_span: Optional[str] = field(default=None, repr=False)

    def __post_init__(self):
        if self.sound_type not in SOUND_TYPES:
            raise ValueError(f"unknown sound_type: {self.sound_type!r}")
        if self.confidence not in CONFIDENCE:
            raise ValueError(f"unknown confidence: {self.confidence!r}")
        if self.source_section not in SOURCE_SECTION:
            raise ValueError(f"unknown source_section: {self.source_section!r}")

    def as_dict(self) -> dict:
        d = asdict(self)
        d.pop("raw_span", None)
        return d
