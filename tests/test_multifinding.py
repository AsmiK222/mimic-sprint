"""
Section 4.3 gate. The brief: "Both test sentences must produce the correct number
of distinct findings before you scale to the full extraction."

This is the ONE case where fabricated text is sanctioned — the brief supplies these
as the pre-scale gate. Everything else must be validated on real MIMIC records.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from extract import extract_findings

def _show(fs):
    for f in fs:
        print(f"    sound={f.sound_type:<14} qual={str(f.qualifier):<12} "
              f"zone={f.zone:<12} present={f.present!s:<5} conf={f.confidence}")

def test_A():
    txt = ("There were coarse inspiratory crackles at the right base "
           "and diffuse expiratory wheezes bilaterally.")
    fs = extract_findings(txt)
    print("TEST A  (expect TWO findings)")
    _show(fs)
    assert len(fs) == 2, f"expected 2 findings, got {len(fs)}"
    a, b = fs
    assert a.sound_type == "coarse_crackle" and a.qualifier == "inspiratory"
    assert a.zone == "Z07/Z15" and a.present is True
    assert b.sound_type == "wheeze" and b.qualifier == "expiratory"
    assert b.zone == "bilateral" and b.present is True
    print("  -> PASS\n")

def test_B():
    txt = ("Breath sounds were decreased at the left base with no crackles "
           "or wheezes appreciated.")
    fs = extract_findings(txt)
    print("TEST B  (expect THREE findings; crackle & wheeze negated via conjunction scope)")
    _show(fs)
    assert len(fs) == 3, f"expected 3 findings, got {len(fs)}"
    by = {f.sound_type: f for f in fs}
    assert by["diminished"].present is True and by["diminished"].zone == "Z08/Z16"
    assert by["crackle"].present is False and by["crackle"].zone == "Z08/Z16"
    assert by["wheeze"].present is False and by["wheeze"].zone == "Z08/Z16"
    print("  -> PASS\n")

if __name__ == "__main__":
    test_A()
    test_B()
    print("Both Section 4.3 gates PASS. Cleared to scale extraction.")
