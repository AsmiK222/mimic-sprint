"""
Tests for the Llama extractor's PARSING/VALIDATION layer, with the model call mocked.
The network call to Ollama is trivial; the risk is in trusting model output, so that
is what we verify: malformed JSON, bad sound types, bad zones, and the cross-check.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import extract_llm
from extract_llm import parse_response, extract_findings_llm


def test_valid_multifinding():
    raw = ('{"findings":[{"sound_type":"coarse_crackle","qualifier":"inspiratory",'
           '"zone":"Z07/Z15","present":true,"confidence":"high"},'
           '{"sound_type":"wheeze","qualifier":"expiratory","zone":"bilateral",'
           '"present":true,"confidence":"high"}]}')
    fs, dropped = parse_response(raw, hadm_id="h", subject_id="s",
                                disease="pneumonia", source_section="admission_exam")
    assert dropped == 0 and len(fs) == 2
    assert fs[0].sound_type == "coarse_crackle" and fs[0].zone == "Z07/Z15"
    assert fs[1].zone == "bilateral" and fs[1].present is True
    print("valid multi-finding parsed: PASS")


def test_negation_and_uncertain():
    raw = ('{"findings":[{"sound_type":"diminished","zone":"Z08/Z16","present":true,"confidence":"high"},'
           '{"sound_type":"crackle","zone":"Z08/Z16","present":false,"confidence":"high"},'
           '{"sound_type":"fine_crackle","qualifier":"atelectatic","zone":"Z07/Z08/Z15/Z16",'
           '"present":true,"confidence":"uncertain"}]}')
    fs, dropped = parse_response(raw, hadm_id="h", subject_id="s",
                                disease="chf_pulm_oedema", source_section="admission_exam")
    assert dropped == 0 and len(fs) == 3
    by = {f.sound_type: f for f in fs}
    assert by["crackle"].present is False
    assert by["fine_crackle"].confidence == "uncertain"
    print("negation + uncertain preserved: PASS")


def test_malformed_and_invalid_dropped():
    # not JSON at all
    fs, dropped = parse_response("sorry, here are the findings: ...", hadm_id="h",
                                subject_id="s", disease="x", source_section="admission_exam")
    assert fs == [] and dropped == 1
    # invalid sound type + invalid zone -> item dropped / zone coerced
    raw = ('{"findings":[{"sound_type":"crackling_noise","zone":"Z99","present":true},'
           '{"sound_type":"wheeze","zone":"leftish","present":true,"confidence":"high"}]}')
    fs, dropped = parse_response(raw, hadm_id="h", subject_id="s",
                                disease="x", source_section="admission_exam")
    assert dropped == 1                      # bogus sound type dropped
    assert len(fs) == 1 and fs[0].sound_type == "wheeze"
    assert fs[0].zone == "unknown"           # unparseable zone coerced to unknown
    print("malformed JSON + invalid fields handled: PASS")


def test_drop_in_shape(monkeypatch_ollama=None):
    # monkeypatch the model call so no network is needed
    canned = ('{"findings":[{"sound_type":"crackle","zone":"Z07/Z08/Z15/Z16",'
              '"present":true,"confidence":"high"}]}')
    extract_llm._ollama = lambda *a, **k: canned
    fs = extract_findings_llm("bibasilar crackles", hadm_id="h1", subject_id="s1",
                              disease_category="chf_pulm_oedema")
    assert len(fs) == 1 and fs[0].zone == "Z07/Z08/Z15/Z16"
    assert type(fs[0]).__name__ == "Finding"     # same return type as rule-based
    print("extract_findings_llm drop-in shape: PASS")


def test_cross_check_flags_disagreement():
    # model says wheeze PRESENT; rule engine on this text says wheeze NEGATED -> flag
    extract_llm._ollama = lambda *a, **k: (
        '{"findings":[{"sound_type":"wheeze","zone":"unknown","present":true,"confidence":"high"}]}')
    fs = extract_findings_llm("no wheezes", hadm_id="h", subject_id="s",
                              disease_category="x", cross_check=True)
    assert fs[0].confidence == "uncertain"   # disagreement downgraded for human review
    print("cross-check flags model/rule disagreement: PASS")


if __name__ == "__main__":
    test_valid_multifinding()
    test_negation_and_uncertain()
    test_malformed_and_invalid_dropped()
    test_drop_in_shape()
    test_cross_check_flags_disagreement()
    print("All Llama-extractor parse/validate tests PASS (model call mocked).")
