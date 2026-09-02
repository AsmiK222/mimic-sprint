"""
Section-detector + template-detector tests on SYNTHETIC MIMIC-style notes.

These notes are hand-written to exercise the LOGIC (explicit vs positional labels,
missing admission exam, forward-copy, CTAB-in-severe). They are NOT real MIMIC data
and NOT an accuracy claim — real header variants get sampled during the Day 1-2 read.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from sections import get_admission_exam, get_chest_text, admission_exam_found, detect_sections
from templates import flag_admission_exam

# --- Note 1: unlabeled 'Physical Exam:' (admission by position) + explicit discharge exam
NOTE1 = """Chief Complaint: cough
History of Present Illness: 68M with fever and productive cough.
Physical Exam:
VS: T 38.9 HR 104
GENERAL: ill-appearing
LUNGS: Coarse inspiratory crackles at the right base. No wheezes.
CV: RRR
Pertinent Results: WBC 15.2
Brief Hospital Course: Treated with ceftriaxone, improved.
Discharge Medications: amoxicillin
Discharge Physical Exam:
LUNGS: Clear to auscultation bilaterally.
Discharge Condition: stable
"""

# --- Note 2: explicit admission + explicit discharge PE
NOTE2 = """History of Present Illness: COPD exacerbation.
ADMISSION PHYSICAL EXAM:
CHEST: Diffuse expiratory wheezes throughout. No crackles.
Brief Hospital Course: nebs and steroids.
DISCHARGE PHYSICAL EXAM:
CHEST: Improved air entry, occasional wheeze.
"""

# --- Note 3: only an admission exam, no discharge PE
NOTE3 = """Physical Examination:
LUNGS: Bibasilar crackles. Dullness at left base.
Pertinent Results: CXR bilateral infiltrates.
Brief Hospital Course: diuresed.
"""

# --- Note 4: no PE section at all -> admission exam NOT found
NOTE4 = """Chief Complaint: syncope
History of Present Illness: transient LOC.
Pertinent Results: EKG normal.
Brief Hospital Course: observed overnight.
"""

# --- Note 5: forward-copied chest text (admission == a later note)
NOTE5_ADM_CHEST = "Inspiratory crackles at the right lower lobe posteriorly. No wheezes."
NOTE5_DAY3_CHEST = "Inspiratory crackles at the right lower lobe posteriorly. No wheezes."


def test_note1():
    adm = get_admission_exam(NOTE1)
    assert adm is not None and adm.kind == "admission_exam"
    assert adm.confidence == "positional_heuristic"
    chest = get_chest_text(adm)
    assert "crackles at the right base" in chest.lower()
    # the discharge CTAB must NOT be what we return
    assert "clear to auscultation" not in (chest or "").lower()
    kinds = {s.kind for s in detect_sections(NOTE1) if "physical" in s.label.lower() or "exam" in s.label.lower()}
    assert "discharge" in kinds
    print("Note1 (positional admission + explicit discharge): PASS")


def test_note2():
    adm = get_admission_exam(NOTE2)
    assert adm.kind == "admission_exam" and adm.confidence == "explicit_label"
    chest = get_chest_text(adm)
    assert "wheezes throughout" in chest.lower()
    print("Note2 (explicit admission + explicit discharge): PASS")


def test_note3():
    adm = get_admission_exam(NOTE3)
    assert adm is not None and get_chest_text(adm).lower().startswith("bibasilar")
    print("Note3 (admission only): PASS")


def test_note4():
    assert admission_exam_found(NOTE4) is False
    print("Note4 (no PE section -> admission not found): PASS")


def test_templates():
    # forward-copy
    f = flag_admission_exam(NOTE5_ADM_CHEST, other_note_bodies=[NOTE5_DAY3_CHEST])
    assert f.forward_copied and f.excluded
    # CTAB in a confirmed-severe record
    g = flag_admission_exam("Lungs clear to auscultation bilaterally.", apache=22)
    assert g.ctab_in_severe and g.excluded
    # thin PE
    h = flag_admission_exam("Lungs clear.", apache=5)
    assert h.thin_pe
    # a legit rich admission exam is NOT excluded
    ok = flag_admission_exam(
        "Coarse inspiratory crackles at the right base with dullness to percussion "
        "and increased tactile fremitus over the right lower lobe. No wheezes.",
        apache=8)
    assert not ok.excluded
    print("Templates (forward-copy, ctab-severe, thin-pe, clean): PASS")


if __name__ == "__main__":
    test_note1(); test_note2(); test_note3(); test_note4(); test_templates()
    print("All section + template logic tests PASS.")
