"""
Rule-based auscultation-finding extractor (v0).

Design stance (decision log): we start dependency-light and fully transparent
rather than reaching for medspaCy on day 1. Reasons:
  - The Section 4.3 gate is about *conjunction-scope negation* and *multi-finding
    splitting*. Hand-written scope logic that we can read line-by-line is easier
    to certify against those gates than NegEx's default forward-window behaviour.
  - No GPU / no model downloads needed; runs anywhere the sprint infra runs.
  - medspaCy's ConText/NegEx is planned as an ENHANCEMENT for broader real-note
    recall once we've read 20-30 real admission exams. This v0 defines the
    contract and passes the gates; real documentation patterns tune the lexicon.

What this file does NOT do yet (tracked, not hidden):
  - section detection (admission vs discharge) — separate module, needs real notes
  - template-propagation detection — needs multi-note admissions (real data)
  - paraphrase / free-text recall beyond the lexicon
These are deliberately deferred to post-credentialing because they can only be
validated on real MIMIC records (the brief forbids validating on fabricated text).
"""
from __future__ import annotations
import re
from typing import List, Optional

from schema import Finding
from zones import map_location, LOCATION_SURFACE

# --- lexicons ---------------------------------------------------------------

# surface -> canonical sound_type. 'diminished' is handled separately (it needs a
# decreased/reduced modifier on breath sounds / air entry).
_SOUND = [
    (r"crackles?|rales?|crepitations?|creps?", "crackle"),
    (r"wheez(?:es|ing)?", "wheeze"),
    (r"rhonch(?:i|us)", "rhonchi"),
    (r"bronchial\s+(?:breath(?:ing)?|breath\s+sounds)", "bronchial"),
    (r"stridor", "stridor"),
    (r"pleural\s+rub|friction\s+rub", "pleural_rub"),
    (r"clear\s+to\s+auscultation(?:\s+bilaterally)?|\bctab?\b|lungs?\s+clear|\bclear\b", "clear"),
]
_SOUND_RE = [(re.compile(p, re.I), c) for p, c in _SOUND]

# 'diminished' family: a decreased/reduced/absent modifier applied to breath
# sounds or air entry, in either order.
_DIMINISHED_RE = re.compile(
    r"(?:(decreased|diminished|reduced|absent|poor)\s+(?:breath\s+sounds?|air\s+(?:entry|movement))"
    r"|(?:breath\s+sounds?|air\s+(?:entry|movement))\s+(?:were|are|was|is)?\s*"
    r"(decreased|diminished|reduced|absent|poor)"
    # real MIMIC: 'decreased throughout' / 'diminished at the bases' — no 'breath sounds'
    r"|(decreased|diminished|reduced|absent)\s+(?=throughout|bilateral|bibasil|bibasal|both\s+bas"
    r"|at\s+the?\s|at\s+bas|over\s|in\s+the|(?:left|right)\b))",
    re.I,
)

_MORPH = re.compile(r"\b(fine|coarse)\b", re.I)         # folds into crackle sound_type
_PHASE = re.compile(r"\b(end[- ]inspiratory|end[- ]expiratory|inspiratory|expiratory|biphasic)\b", re.I)

# qualifiers that force confidence=uncertain and exclusion from disease numerators
_UNCERTAIN_QUAL = re.compile(
    r"\b(atelectatic|positional|likely\s+atelectatic|resolving|improving|previously\s+noted|prior)\b",
    re.I,
)

# negation triggers (NegEx-style). 'without' handled specially for double-negation.
_NEG = re.compile(r"\b(no|not|without|denies|denied|negative\s+for|absent|no\s+evidence\s+of|ruled?\s+out)\b", re.I)
# clause-break tokens that STOP a forward negation scope
_CLAUSE_BREAK = re.compile(r"\b(with|but|however|although|though|otherwise)\b|[;.]")


def _find_locations(text: str):
    """Return list of (start, end, phrase) location spans, longest-match first."""
    spans = []
    lowered = text.lower()
    for surf in LOCATION_SURFACE:  # already longest-first
        for m in re.finditer(re.escape(surf), lowered):
            # skip if this span is already covered by a longer earlier match
            if any(s <= m.start() and m.end() <= e for s, e, _ in spans):
                continue
            spans.append((m.start(), m.end(), surf))
    spans.sort(key=lambda x: x[0])
    return spans


def _sound_mentions(text: str):
    """Return ordered list of (start, end, canonical_sound, surface) mentions."""
    mentions = []

    for m in _DIMINISHED_RE.finditer(text):
        mentions.append((m.start(), m.end(), "diminished", m.group(0)))

    for rx, canon in _SOUND_RE:
        for m in rx.finditer(text):
            # avoid double-counting 'breath sounds' captured by diminished rule
            if any(s <= m.start() < e for s, e, _, _ in mentions):
                continue
            mentions.append((m.start(), m.end(), canon, m.group(0)))

    mentions.sort(key=lambda x: x[0])
    return mentions


def _gap(a_start, a_end, b_start, b_end) -> int:
    """Character gap between two spans (0 if they overlap)."""
    if a_end <= b_start:
        return b_start - a_end
    if b_end <= a_start:
        return a_start - b_end
    return 0


def _assign_locations(mentions, loc_spans):
    """
    Bind each location span to its NEAREST sound mention (by char gap). Returns a
    dict: mention_index -> list of location phrases owned by that mention.
    This is what makes 'right base' attach to the crackle and 'diffuse ...
    bilaterally' attach to the wheeze in one sentence.
    """
    owned = {i: [] for i in range(len(mentions))}
    for ls, le, phrase in loc_spans:
        if not mentions:
            break
        best = min(range(len(mentions)),
                   key=lambda i: _gap(ls, le, mentions[i][0], mentions[i][1]))
        owned[best].append(phrase)
    return owned


def _combine_zones(phrases):
    """Merge location phrases owned by one finding. 'bilateral' token wins."""
    results = [map_location(p) for p in phrases]
    for zones, _ in results:
        if zones == "bilateral":
            return "bilateral"
    specifics = [z for z, _ in results if isinstance(z, list) and len(z) < 16]
    if specifics:
        merged = sorted(set().union(*specifics))
        return merged
    all16 = [z for z, _ in results if isinstance(z, list) and len(z) == 16]
    if all16:
        return all16[0]
    return "unknown"


def _inherited_location(pos: int, loc_spans):
    """For findings with no owned location, inherit the nearest PRECEDING clause
    location (then nearest following). Lets 'no crackles or wheezes' pick up the
    earlier 'left base'."""
    preceding = [s for s in loc_spans if s[1] <= pos]
    if preceding:
        return max(preceding, key=lambda x: x[1])[2]
    following = [s for s in loc_spans if s[0] >= pos]
    if following:
        return min(following, key=lambda x: x[0])[2]
    return None


def _is_negated(pos: int, text: str) -> tuple[bool, bool]:
    """
    Forward-scope negation. A mention at char `pos` is negated if a trigger occurs
    before it with no clause-break token in between.
    Returns (negated, double_negation).
    """
    double = False
    last_trigger = None
    for m in _NEG.finditer(text):
        if m.start() >= pos:
            break
        # double negation: 'not without' -> positive but uncertain
        if m.group(0).lower() == "without":
            pre = text[max(0, m.start() - 6):m.start()].lower()
            if "not" in pre:
                double = True
        last_trigger = m
    if last_trigger is None:
        return False, False
    # is there a clause break between the trigger and the mention?
    between = text[last_trigger.end():pos]
    if _CLAUSE_BREAK.search(between):
        return False, False
    return True, double


def extract_findings(
    text: str,
    *,
    hadm_id: str = "TEST",
    subject_id: str = "TEST",
    disease_category: str = "unknown",
    source_section: str = "unknown",
) -> List[Finding]:
    """Extract structured findings from ONE physical-exam sentence/snippet."""
    loc_spans = _find_locations(text)
    mentions = _sound_mentions(text)
    owned = _assign_locations(mentions, loc_spans)
    findings: List[Finding] = []

    for idx, (start, end, canon, surface) in enumerate(mentions):
        if canon == "clear":
            # 'clear to auscultation' is not an adventitious finding; we record it
            # as sound_type=clear/present=True so the template detector can use it
            # downstream, but it never enters an adventitious CPT numerator.
            pass

        # --- qualifiers ---
        # bound the qualifier search to this finding's territory: from the previous
        # mention's end to the next mention's start, so a trailing hedge like
        # ", likely atelectatic" is caught without bleeding into a neighbour finding.
        prev_end = mentions[idx - 1][1] if idx > 0 else 0
        next_start = mentions[idx + 1][0] if idx + 1 < len(mentions) else len(text)
        w_lo = max(prev_end, start - 30)
        w_hi = min(next_start, end + 45)
        window = text[w_lo:w_hi]
        sound_type = canon
        qualifier: Optional[str] = None
        confidence = "high"

        if canon == "crackle":
            mo = _MORPH.search(window)
            if mo:
                sound_type = f"{mo.group(1).lower()}_crackle"
        ph = _PHASE.search(window)
        if ph:
            qualifier = ph.group(1).lower().replace(" ", "-")
        uq = _UNCERTAIN_QUAL.search(window)
        if uq:
            qualifier = uq.group(1).lower().replace(" ", "_")
            confidence = "uncertain"

        # --- negation ---
        negated, double = _is_negated(start, text)
        present = not negated
        if double:                       # 'not without crackles' -> positive, hedged
            present = True
            confidence = "uncertain"
        # temporally qualified positives are also hedged
        if uq and present:
            confidence = "uncertain"

        # --- zone: own adjacent location first, else inherit clause location ---
        own = owned.get(idx, [])
        if own:
            zone: str | list = _combine_zones(own)
        else:
            inh = _inherited_location(start, loc_spans)
            zone = _combine_zones([inh]) if inh else "unknown"

        # a finding can resolve to multiple Z-codes; emit the schema-legal string.
        # For multi-zone results we join with '/' (matches the brief's Z07/Z15 style).
        if isinstance(zone, list):
            zone_str = "/".join(zone) if len(zone) <= 4 else "diffuse_all16"
        else:
            zone_str = zone

        findings.append(
            Finding(
                hadm_id=hadm_id,
                subject_id=subject_id,
                disease_category=disease_category,
                sound_type=sound_type,
                qualifier=qualifier,
                zone=zone_str,
                present=present,
                confidence=confidence,
                source_section=source_section,
                raw_span=surface,
            )
        )
    return findings
