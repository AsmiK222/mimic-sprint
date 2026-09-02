"""
CPT engine tests. Synthetic findings with HAND-COMPUTED expected counts, so the
counting rules (uncertain excluded from numerator but kept in denominator,
template-excluded dropped entirely, morphology folding) are verified, not assumed.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from schema import Finding
from cpt import compute_cpt, co_occurrence, to_tabular_cpd, canon


def F(hadm, sound, present=True, conf="high", disease="pneumonia"):
    return Finding(hadm_id=hadm, subject_id="s" + hadm, disease_category=disease,
                   sound_type=sound, present=present, confidence=conf,
                   source_section="admission_exam", zone="bilateral")


def build():
    """
    Pneumonia records (hand-designed):
      p1 low  : coarse_crackle present high        -> crackle HIT
      p2 low  : crackle present high + wheeze high -> crackle HIT, wheeze HIT
      p3 low  : wheeze present high                -> crackle MISS
      p4 low  : crackle NEGATED                    -> crackle MISS
      p5 high : crackle present high               -> crackle HIT
      p6 high : crackle present high + wheeze high -> crackle HIT, wheeze HIT
      p7 high : fine_crackle present high          -> crackle HIT (morphology folds)
      p8 high : crackle UNCERTAIN (atelectatic)    -> in denominator, NOT numerator
      p9      : template_excluded                  -> dropped entirely
    Expected pooled : n=8 (p1..p8), k=6  (p1,p2,p5,p6,p7 = 5 ... recount below)
      crackle hits: p1,p2,p5,p6,p7 = 5 ; denominator p1..p8 = 8
      low stratum : p1..p4 -> n=4, hits p1,p2 = 2
      high stratum: p5..p8 -> n=4, hits p5,p6,p7 = 3
    """
    fs = [
        F("p1", "coarse_crackle"),
        F("p2", "crackle"), F("p2", "wheeze"),
        F("p3", "wheeze"),
        F("p4", "crackle", present=False),
        F("p5", "crackle"),
        F("p6", "crackle"), F("p6", "wheeze"),
        F("p7", "fine_crackle"),
        F("p8", "crackle", conf="uncertain"),
        F("p9", "crackle", conf="template_excluded"),
    ]
    sev = {"p1": "low", "p2": "low", "p3": "low", "p4": "low",
           "p5": "high", "p6": "high", "p7": "high", "p8": "high", "p9": "high"}
    return fs, sev


def test_counts():
    fs, sev = build()
    e = compute_cpt(fs, sev, disease="pneumonia", sound_type="crackle", n_cohort=10)
    assert canon("fine_crackle") == "crackle"
    assert (e.k_pooled, e.n_pooled) == (5, 8), (e.k_pooled, e.n_pooled)
    assert (e.k_low, e.n_low) == (2, 4), (e.k_low, e.n_low)
    assert (e.k_high, e.n_high) == (3, 4), (e.k_high, e.n_high)
    assert e.template_excluded == 1
    assert e.uncertain_excluded == 1
    assert abs(e.extraction_rate - 0.8) < 1e-9      # 8 usable of 10 cohort
    print(f"counting rules: PASS  (pooled {e.k_pooled}/{e.n_pooled}, "
          f"low {e.k_low}/{e.n_low}, high {e.k_high}/{e.n_high}, "
          f"tmpl_excl={e.template_excluded}, uncertain_excl={e.uncertain_excluded})")
    return e


def test_severity_and_risk(e):
    # pooled 5/8=0.625, low 2/4=0.500 -> bias +12.5pp -> 'moderate'
    b = e.severity_bias_pp
    assert 12.0 < b < 13.0, b
    assert e.severity_bias_label == "moderate"
    rating, reason = e.transfer_risk
    assert rating == "High"          # low-sev N=4 (<20) + moderate bias
    print(f"severity bias {b:+.1f}pp -> '{e.severity_bias_label}'; transfer_risk={rating}: PASS")


def test_chf_always_high_risk():
    # realistic CHF size (>= MIN_CALIBRATION_N) so this tests the overrepresentation
    # path, not the thin-cohort path; real CHF is 26,985 admissions.
    fs = [F(f"c{i}", "crackle", disease="chf_pulm_oedema") for i in range(200)]
    sev = {f"c{i}": ("low" if i < 130 else "high") for i in range(200)}
    e = compute_cpt(fs, sev, disease="chf_pulm_oedema", sound_type="crackle", n_cohort=200)
    assert e.calibration_eligible and e.n_low == 130
    rating, reason = e.transfer_risk
    assert rating == "High" and "CHF overrepresented" in reason
    print("CHF flagged High transfer risk regardless of stability: PASS")


def test_validation_only_thin_cohort():
    # a thin cohort (below MIN_CALIBRATION_N) is validation-only regardless of disease
    fs = [F(f"b{i}", "crackle", disease="acute_bronchitis") for i in range(26)]
    sev = {f"b{i}": "low" for i in range(26)}
    e = compute_cpt(fs, sev, disease="acute_bronchitis", sound_type="crackle", n_cohort=26)
    rating, reason = e.transfer_risk
    assert rating == "High" and not e.calibration_eligible and "VALIDATION-ONLY" in reason
    print("thin cohort -> validation-only, not calibration-eligible: PASS")


def test_cooccurrence():
    fs, _ = build()
    co = co_occurrence(fs, disease="pneumonia", a="crackle", b="wheeze")
    # usable n=8; crackle 5/8=.625; wheeze p2,p3,p6 = 3/8=.375; both p2,p6 = 2/8=.25
    assert co.n == 8
    assert abs(co.p_a - 0.625) < 1e-9 and abs(co.p_b - 0.375) < 1e-9
    assert abs(co.p_both - 0.25) < 1e-9
    assert abs(co.expected - 0.234375) < 1e-9
    assert co.verdict.startswith("holds")      # ratio ~1.07
    print(f"co-occurrence arithmetic: PASS  (ratio {co.ratio:.2f}x -> {co.verdict[:20]}...)")


def test_pgmpy_emission(e):
    cpd = to_tabular_cpd(e, "Crackle_Pattern", "P_Consolidation", p_given_absent=0.12)
    vals = cpd.get_values()
    # column 1 (disease present) must carry the LOW-SEVERITY estimate 0.50
    assert abs(vals[1][1] - e.p_low[0]) < 1e-9
    assert abs(vals[1][0] - 0.12) < 1e-9
    assert all(abs(sum(vals[:, c]) - 1.0) < 1e-9 for c in range(vals.shape[1]))
    print(f"pgmpy TabularCPD emission (low-sev in disease-present column): PASS")


if __name__ == "__main__":
    e = test_counts()
    test_severity_and_risk(e)
    test_chf_always_high_risk()
    test_validation_only_thin_cohort()
    test_cooccurrence()
    test_pgmpy_emission(e)
    print("\n--- Section 2.1 rendered entry ---")
    print(e.render())
    print()
    print(co_occurrence(*build()[:1], disease="pneumonia").render())
    print("\nAll CPT / validity tests PASS.")
