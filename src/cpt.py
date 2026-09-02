"""
CPT computation + validity assessment (brief Component 3 — THE primary deliverable).

"The CPT table is not the deliverable. The CPT table plus its validity
characterisation is the deliverable."

Produces, per disease x sound_type:
  * pooled / low-severity / high-severity P(sound | disease) with 95% Wilson CIs
  * severity bias  = |pooled - low_severity| in percentage points  (transferability)
  * documentation bias flag (template exclusions + extraction rate)
  * transfer risk  Low / Medium / High for Indian primary care calibration
  * a Section 2.1-format rendered entry
  * a pgmpy TabularCPD built from the LOW-SEVERITY stratum

Plus the co-occurrence independence check for the Noisy-OR assumption.

--- Counting rules (explicit; each is a judgment call worth auditing) ------------
DENOMINATOR = admissions for that disease that yielded an extractable admission
  exam AND were not template-excluded. Records with no identifiable admission exam
  are NOT silently counted as negatives — they are reported via extraction_rate,
  which is the brief's quantitative proxy for documentation-completeness bias.
NUMERATOR   = admissions with >=1 finding of that sound type with present=True AND
  confidence='high'. Per Parsing Challenge 4, confidence='uncertain' findings
  (atelectatic / positional / temporal / double-negated) are EXCLUDED FROM THE
  NUMERATOR but remain in the denominator, exactly as the brief specifies. Bias
  direction: this pushes estimates slightly DOWN, which is the conservative
  direction for an antibiotic-prescribing model. Documented, not hidden.
MORPHOLOGY  = fine_crackle / coarse_crackle fold into 'crackle' for the main CPT;
  morphology is reported separately as a qualifier breakdown.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Iterable, Optional
from collections import defaultdict

from stats import wilson

# folded for CPT purposes
_FOLD = {"fine_crackle": "crackle", "coarse_crackle": "crackle"}
# 'clear' is not an adventitious finding and never gets its own CPT
_NON_ADVENTITIOUS = {"clear"}


def canon(sound_type: str) -> str:
    return _FOLD.get(sound_type, sound_type)


# --- record-level aggregation ------------------------------------------------

def _by_record(findings: Iterable) -> dict:
    """hadm_id -> {'disease':..., 'present_high':set(sounds), 'any':bool, 'excluded':bool}"""
    recs: dict = {}
    for f in findings:
        r = recs.setdefault(f.hadm_id, {
            "disease": f.disease_category, "present_high": set(),
            "uncertain": set(), "any": False, "excluded": False,
        })
        if f.confidence == "template_excluded":
            r["excluded"] = True
            continue
        r["any"] = True
        s = canon(f.sound_type)
        if s in _NON_ADVENTITIOUS:
            continue
        if f.present and f.confidence == "high":
            r["present_high"].add(s)
        elif f.present and f.confidence == "uncertain":
            r["uncertain"].add(s)
    return recs


@dataclass
class CPTEntry:
    disease: str
    sound_type: str
    k_pooled: int; n_pooled: int
    k_low: int;    n_low: int
    k_high: int;   n_high: int
    template_excluded: int = 0
    extraction_rate: Optional[float] = None
    uncertain_excluded: int = 0

    # --- derived ---
    @property
    def p_pooled(self):  return wilson(self.k_pooled, self.n_pooled)
    @property
    def p_low(self):     return wilson(self.k_low, self.n_low)
    @property
    def p_high(self):    return wilson(self.k_high, self.n_high)

    @property
    def severity_bias_pp(self) -> Optional[float]:
        """Pooled minus low-severity, in percentage points. The transferability number."""
        if self.n_low == 0 or self.n_pooled == 0:
            return None
        return (self.p_pooled[0] - self.p_low[0]) * 100

    @property
    def severity_bias_label(self) -> str:
        b = self.severity_bias_pp
        if b is None:
            return "unknown (no low-severity stratum)"
        a = abs(b)
        return "large" if a >= 20 else "moderate" if a >= 10 else "small"

    @property
    def documentation_bias(self) -> str:
        er = self.extraction_rate
        if self.template_excluded == 0 and (er is None or er >= 0.8):
            return "low"
        if (er is not None and er < 0.5) or self.template_excluded >= self.n_pooled * 0.25:
            return "high"
        return "moderate"

    # cohorts below this total N are validation-only: report the CPT, never calibrate
    # the pgmpy model from it. Chosen so the eval hold-out is a genuine subset, not a
    # near-copy of the compute set (bronchiolitis n=26, TB n=56 fail this on real MIMIC).
    MIN_CALIBRATION_N = 150

    @property
    def calibration_eligible(self) -> bool:
        return self.n_pooled >= self.MIN_CALIBRATION_N

    @property
    def transfer_risk(self) -> tuple[str, str]:
        """(rating, reason). Rules are explicit so a reviewer can disagree with them."""
        reasons = []
        score = 0
        # hard override: too few records to calibrate from at all
        if not self.calibration_eligible:
            reasons.append(f"N={self.n_pooled} < {self.MIN_CALIBRATION_N} — VALIDATION-ONLY, "
                           f"not for calibration (eval hold-out overlaps compute set)")
            return "High", "; ".join(reasons)
        if self.n_low < 20:
            score += 2; reasons.append(f"low-severity N={self.n_low} <20 (unstable)")
        b = self.severity_bias_pp
        if b is not None and abs(b) >= 20:
            score += 2; reasons.append(f"severity bias {b:+.0f}pp (large)")
        elif b is not None and abs(b) >= 10:
            score += 1; reasons.append(f"severity bias {b:+.0f}pp (moderate)")
        if self.documentation_bias == "high":
            score += 2; reasons.append("high documentation bias")
        elif self.documentation_bias == "moderate":
            score += 1; reasons.append("moderate documentation bias")
        # brief §3.2 is categorical: CHF CPTs are flagged HIGH transfer risk regardless
        # of how well-estimated they are — the conditional may be fine but the prior
        # context is wrong. Same logic for TB (near-absent in MIMIC, central in India).
        # This is a hard override, NOT a score contribution: a large clean sample must
        # not be able to dilute it down to Medium.
        hard_high = None
        if self.disease == "chf_pulm_oedema":
            hard_high = "CHF overrepresented in MIMIC vs Indian primary care (prior context wrong)"
        elif self.disease == "tb":
            hard_high = "TB near-absent in MIMIC; central to Indian LRTI differential"
        if hard_high:
            reasons.insert(0, hard_high)
            return "High", "; ".join(reasons)
        rating = "High" if score >= 3 else "Medium" if score >= 1 else "Low"
        return rating, "; ".join(reasons) if reasons else "stable N, small severity bias, good documentation"

    def render(self) -> str:
        pp, plo, phi = self.p_pooled
        lp, llo, lhi = self.p_low
        hp, hlo, hhi = self.p_high
        b = self.severity_bias_pp
        rating, reason = self.transfer_risk
        er = "n/a" if self.extraction_rate is None else f"{self.extraction_rate:.0%}"
        flag = lambda n: "  <-- N<20" if n < 20 else ""
        return "\n".join([
            f"disease          : {self.disease}",
            f"sound_type       : {self.sound_type}",
            f"zone             : bilateral/marginalised (zone-level N insufficient)",
            "",
            f"p_present_pooled : {pp:.2f}   [95% CI: {plo:.2f}-{phi:.2f}, N={self.n_pooled}]{flag(self.n_pooled)}",
            f"p_present_low_sev: {lp:.2f}   [95% CI: {llo:.2f}-{lhi:.2f}, N={self.n_low}]{flag(self.n_low)}   # ward/APACHE<10",
            f"p_present_high_sev:{hp:.2f}   [95% CI: {hlo:.2f}-{hhi:.2f}, N={self.n_high}]{flag(self.n_high)}   # ICU/APACHE>=15",
            "",
            "# Validity assessment",
            f"severity_bias    : {self.severity_bias_label}"
            + (f"  ({b:+.0f}pp pooled vs low-severity)" if b is not None else ""),
            f"documentation_bias: {self.documentation_bias}  (template_excluded={self.template_excluded}, "
            f"extraction_rate={er}, uncertain_excluded={self.uncertain_excluded})",
            f"transfer_risk    : {rating} — {reason}",
            f"                   calibrate with the LOW-SEVERITY stratum ({lp:.2f}), not pooled ({pp:.2f}).",
        ])


def compute_cpt(findings: Iterable,
                severity_by_hadm: dict,
                *,
                disease: str,
                sound_type: str,
                n_cohort: Optional[int] = None) -> CPTEntry:
    """n_cohort: total admissions in the disease cohort (for extraction_rate)."""
    recs = _by_record(findings)
    st = canon(sound_type)

    k = n = kl = nl = kh = nh = 0
    excluded = uncertain = 0
    for hadm_id, r in recs.items():
        if r["disease"] != disease:
            continue
        if r["excluded"]:
            excluded += 1
            continue
        if not r["any"]:
            continue
        hit = st in r["present_high"]
        if st in r["uncertain"]:
            uncertain += 1
        n += 1; k += int(hit)
        strat = severity_by_hadm.get(hadm_id)
        if strat == "low":
            nl += 1; kl += int(hit)
        elif strat == "high":
            nh += 1; kh += int(hit)

    er = None if not n_cohort else n / n_cohort
    return CPTEntry(disease, st, k, n, kl, nl, kh, nh,
                    template_excluded=excluded, extraction_rate=er,
                    uncertain_excluded=uncertain)


# --- co-occurrence / Noisy-OR independence check ----------------------------

@dataclass
class CoOccurrence:
    disease: str
    a: str; b: str
    n: int
    p_a: float; p_b: float; p_both: float

    @property
    def expected(self) -> float:
        return self.p_a * self.p_b

    @property
    def ratio(self) -> Optional[float]:
        return None if self.expected == 0 else self.p_both / self.expected

    @property
    def verdict(self) -> str:
        r = self.ratio
        if r is None:
            return "undefined (a marginal is zero)"
        if r > 1.5:
            return "VIOLATED — empirical co-occurrence exceeds independence; Noisy-OR will be overconfident"
        if r < 0.67:
            return "VIOLATED (negative dependence) — findings co-occur less than independent"
        return "holds approximately"

    def render(self) -> str:
        r = "n/a" if self.ratio is None else f"{self.ratio:.2f}x"
        return "\n".join([
            f"co-occurrence   : {self.disease}  P({self.a} AND {self.b} | disease)",
            f"  empirical     : {self.p_both:.3f}   (N={self.n})",
            f"  independent   : {self.expected:.3f}   = P({self.a})={self.p_a:.3f} x P({self.b})={self.p_b:.3f}",
            f"  ratio         : {r}",
            f"  verdict       : {self.verdict}",
        ])


def co_occurrence(findings: Iterable, *, disease: str,
                  a: str = "crackle", b: str = "wheeze") -> CoOccurrence:
    recs = _by_record(findings)
    a, b = canon(a), canon(b)
    n = ka = kb = kboth = 0
    for r in recs.values():
        if r["disease"] != disease or r["excluded"] or not r["any"]:
            continue
        n += 1
        ha, hb = a in r["present_high"], b in r["present_high"]
        ka += ha; kb += hb; kboth += (ha and hb)
    f = lambda x: x / n if n else 0.0
    return CoOccurrence(disease, a, b, n, f(ka), f(kb), f(kboth))


# --- pgmpy emission ---------------------------------------------------------

def to_tabular_cpd(entry: CPTEntry, node_name: str, parent: str,
                   p_given_absent: Optional[float] = None):
    """
    Build a pgmpy TabularCPD for a binary finding node with a binary disease parent.

    IMPORTANT SEMANTICS (see DECISION_LOG D14): columns are parent states
    [disease_absent, disease_present]; rows are [finding_absent, finding_present].
    We use the LOW-SEVERITY stratum for P(finding | disease present) because that is
    the transfer-safe estimate for Indian primary care. P(finding | disease absent)
    is NOT obtainable from a single-disease cohort — pass it in from the complement
    cohort (all other diseases) or a literature value; it defaults to a placeholder
    that is flagged rather than silently invented.
    """
    from pgmpy.factors.discrete import TabularCPD
    p_present = entry.p_low[0] if entry.n_low > 0 else entry.p_pooled[0]
    if p_given_absent is None:
        p_given_absent = 0.10   # PLACEHOLDER — replace with complement-cohort estimate
    return TabularCPD(
        node_name, 2,
        [[1 - p_given_absent, 1 - p_present],
         [p_given_absent,     p_present]],
        evidence=[parent], evidence_card=[2],
        state_names={node_name: ["absent", "present"], parent: ["absent", "present"]},
    )


# --- zone-level coverage check (brief Component 3: P(sound|disease,zone) for N>=20) ---

def zone_coverage(findings, *, disease: str, sound_type: str, min_n: int = 20):
    """
    Tally specific-zone documentation for present findings of one sound in one disease.
    A 'zone cell' is a single Z-code; a finding recorded as 'Z07/Z15' contributes to
    BOTH Z07 and Z15 (it documents both). 'bilateral' and 'unknown' are NOT zone cells.
    Returns (per_zone_counts: dict, cells_over_min: dict) so the deliverable can state
    whether any zone-specific CPT was computable or whether marginalisation was forced.
    """
    st = canon(sound_type)
    counts = defaultdict(int)
    # count at the finding level since zone is per-finding
    for f in findings:
        if f.disease_category != disease or canon(f.sound_type) != st:
            continue
        if not f.present or f.confidence != "high":
            continue
        z = f.zone
        if z in ("bilateral", "unknown") or not z:
            continue
        for part in str(z).split("/"):
            if part.startswith("Z"):
                counts[part] += 1
    over = {z: n for z, n in counts.items() if n >= min_n}
    return dict(counts), over


def zone_coverage_line(findings, *, disease: str, sounds=("crackle", "wheeze"), min_n: int = 20) -> str:
    """One-line summary for the deliverable, per disease."""
    bits = []
    for s in sounds:
        counts, over = zone_coverage(findings, disease=disease, sound_type=s, min_n=min_n)
        if over:
            cells = ", ".join(f"{z}(N={n})" for z, n in sorted(over.items()))
            bits.append(f"{s}: zone-specific CPTs computable for {cells}")
        else:
            mx = max(counts.values()) if counts else 0
            top = max(counts, key=counts.get) if counts else "-"
            bits.append(f"{s}: no zone cell reached N>={min_n} (max {top} N={mx}) -> marginalised")
    return "; ".join(bits)
