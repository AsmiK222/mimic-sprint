"""
Map MIMIC free-text location phrases to the TreBle Respire 16-zone schema.

Directly encodes the mapping guidance in brief Section 2.4. Location terms in
notes are coarser than 16 zones, so several phrases map to a SET of zones.
Where nothing is determinable we return zone='unknown' and never fabricate.

Two special sentinel zones (not Z01-Z16):
  'bilateral'  -> "bilateral" without a zone qualifier; gets its own marginalised CPT cell
  'unknown'    -> undeterminable

Decision-log note: "diffuse ... bilaterally" is genuinely ambiguous. The brief's
mapping table says 'Diffuse bilateral -> all 16 zones (low specificity)', but the
Section 4.3 Test A gate expects zone='bilateral' for "diffuse expiratory wheezes
bilaterally". We let the explicit token 'bilateral(ly)' win -> 'bilateral', and
reserve all-16 for spread words WITHOUT a bilateral token ('throughout all lung
fields', Example 2). This is a documented, testable choice, flagged for review on
real notes.
"""
from __future__ import annotations
import re
from typing import List

ALL_16 = [f"Z{n:02d}" for n in range(1, 17)]

# Ordered longest-first so more specific phrases match before generic ones.
# Each entry: (compiled regex, list-of-zones, low_specificity_flag)
_RULES = [
    (r"bibasilar|bibasal|both\s+bases|bilateral\s+bases", ["Z07", "Z08", "Z15", "Z16"], False),
    (r"right\s+(?:lower\s+lobe|base|lower)", ["Z07", "Z15"], False),
    (r"left\s+(?:lower\s+lobe|base|lower)",  ["Z08", "Z16"], False),
    (r"right\s+(?:middle\s+lobe|middle)|\brml\b", ["Z05"], False),
    (r"right\s+apex|right\s+upper|apical\s+right", ["Z01", "Z09"], False),
    (r"left\s+apex|left\s+upper|apical\s+left",    ["Z02", "Z10"], False),
    (r"\bapices\b|bilateral\s+apices|apical(?:\s+predominan\w+)?", ["Z01", "Z02", "Z09", "Z10"], False),
]

# spread terms that mean "everywhere" only when NOT paired with a bilateral token
_DIFFUSE = re.compile(r"throughout(?:\s+all\s+lung\s+fields)?|all\s+lung\s+fields|diffusely|\bdiffuse\b", re.I)
_BILATERAL = re.compile(r"bilateral(?:ly)?", re.I)


def map_location(phrase: str) -> tuple[List[str] | str, bool]:
    """
    Return (zones, low_specificity).
      zones is either a list of Z-codes, the string 'bilateral', or 'unknown'.
    """
    if not phrase:
        return "unknown", False
    p = phrase.lower()

    for pat, zones, low in _RULES:
        if re.search(pat, p):
            return zones, low

    has_bilateral = bool(_BILATERAL.search(p))
    has_diffuse = bool(_DIFFUSE.search(p))

    # 'diffuse ... bilaterally' -> the explicit bilateral token wins (Test A gate)
    if has_bilateral:
        return "bilateral", False
    # 'throughout all lung fields' with no bilateral token -> all 16, low specificity
    if has_diffuse:
        return list(ALL_16), True

    return "unknown", False


# Location phrases we scan for inside a sentence (surface forms -> canonical phrase).
# Longest-first matters for span detection in the extractor.
LOCATION_SURFACE = [
    "bilateral bases", "bibasilar", "bibasal", "both bases", "bilaterally", "bilateral",
    "right lower lobe", "left lower lobe", "right middle lobe",
    "right base", "left base", "right lower", "left lower",
    "right apex", "left apex", "right upper", "left upper",
    "throughout all lung fields", "all lung fields", "throughout",
    "diffuse", "diffusely",
]
