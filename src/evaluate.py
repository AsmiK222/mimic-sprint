"""
Evaluation harness — brief Section 5 must-have #2.

"Precision and recall for sound type, location, and negation, reported separately.
Multi-finding sentences reported separately."

This module also DEFINES the gold-annotation contract: your hand annotations (the
20-30 notes you read on Days 1-2) are stored as records of findings in the same
shape as schema.Finding, and this scorer consumes them. So annotate in this shape
from the start.

Matching policy (a documented judgment call — adjust if your instructor prefers a
stricter rule):
  - Findings are matched per-record, greedily, on canonical sound type (morphology
    like fine/coarse collapses to 'crackle' for the TYPE metric; it is a qualifier,
    not a distinct type).
  - LOCATION is scored only over matched pairs (you can't grade the zone of a finding
    you never detected); 'unknown' in gold is treated as "no location to grade".
  - NEGATION is scored as detection of the NEGATED class specifically, because a
    missed negation creates a false-positive finding — the failure mode that most
    distorts CPTs.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Dict, Iterable
import json

# ---- gold I/O --------------------------------------------------------------

def load_gold(path: str) -> Dict[str, List[dict]]:
    """JSONL, one finding per line, each with a 'hadm_id'. Returns hadm_id -> [findings]."""
    by_rec: Dict[str, List[dict]] = {}
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            f = json.loads(line)
            by_rec.setdefault(f["hadm_id"], []).append(f)
    return by_rec


def canon_sound(st: str) -> str:
    if st in ("fine_crackle", "coarse_crackle"):
        return "crackle"
    return st


# ---- metrics ---------------------------------------------------------------

@dataclass
class PR:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if (self.tp + self.fp) else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if (self.tp + self.fn) else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    def row(self, name: str) -> str:
        return (f"{name:<16} P={self.precision:.3f} R={self.recall:.3f} "
                f"F1={self.f1:.3f}  (tp={self.tp} fp={self.fp} fn={self.fn})")


@dataclass
class Report:
    sound_type: PR = field(default_factory=PR)
    location: PR = field(default_factory=PR)
    negation: PR = field(default_factory=PR)
    multifind_correct: int = 0
    multifind_total: int = 0

    def render(self) -> str:
        mf = (f"{100*self.multifind_correct/self.multifind_total:.0f}%"
              if self.multifind_total else "n/a")
        return "\n".join([
            self.sound_type.row("sound_type"),
            self.location.row("location"),
            self.negation.row("negation"),
            f"multi-finding    count-correct = {mf} "
            f"({self.multifind_correct}/{self.multifind_total} sentences)",
        ])


def _match(gold: List[dict], pred: List[dict]):
    """Greedy 1-1 match on canonical sound type. Returns (pairs, gold_unmatched, pred_unmatched)."""
    g = list(gold)
    p = list(pred)
    pairs = []
    for gi in list(g):
        for pj in list(p):
            if canon_sound(gi["sound_type"]) == canon_sound(pj["sound_type"]):
                pairs.append((gi, pj))
                g.remove(gi)
                p.remove(pj)
                break
    return pairs, g, p


def score(gold_by_rec: Dict[str, List[dict]],
          pred_by_rec: Dict[str, List[dict]]) -> Report:
    rep = Report()
    for hadm_id in gold_by_rec:
        gold = gold_by_rec.get(hadm_id, [])
        pred = pred_by_rec.get(hadm_id, [])
        pairs, g_un, p_un = _match(gold, pred)

        rep.sound_type.tp += len(pairs)
        rep.sound_type.fp += len(p_un)
        rep.sound_type.fn += len(g_un)

        for gi, pj in pairs:
            # location: only grade when gold has a real zone
            if gi.get("zone", "unknown") != "unknown":
                if pj.get("zone") == gi["zone"]:
                    rep.location.tp += 1
                else:
                    rep.location.fp += 1  # detected finding, wrong zone
            # negation: detection of the negated (present=False) class
            g_neg = gi.get("present", True) is False
            p_neg = pj.get("present", True) is False
            if g_neg and p_neg:
                rep.negation.tp += 1
            elif p_neg and not g_neg:
                rep.negation.fp += 1
            elif g_neg and not p_neg:
                rep.negation.fn += 1
        # gold negated findings we missed entirely are negation FNs too
        for gi in g_un:
            if gi.get("present", True) is False:
                rep.negation.fn += 1
    return rep


def score_multifinding(cases: Iterable[tuple[str, int, int]]) -> tuple[int, int]:
    """cases: (sentence, expected_count, predicted_count). Returns (correct, total)."""
    correct = total = 0
    for _sent, exp, got in cases:
        total += 1
        if exp == got:
            correct += 1
    return correct, total


if __name__ == "__main__":
    # tiny self-check on fabricated gold/pred to prove the scorer arithmetic
    gold = {"A": [
        {"hadm_id": "A", "sound_type": "crackle", "zone": "Z07/Z15", "present": True},
        {"hadm_id": "A", "sound_type": "wheeze", "zone": "bilateral", "present": False},
    ]}
    pred = {"A": [
        {"hadm_id": "A", "sound_type": "coarse_crackle", "zone": "Z07/Z15", "present": True},
        {"hadm_id": "A", "sound_type": "wheeze", "zone": "Z08/Z16", "present": False},
    ]}
    print(score(gold, pred).render())
