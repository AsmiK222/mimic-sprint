"""
Local-Llama auscultation extractor via Ollama (brief §4.2 hybrid path).

Pipeline role: sections.get_chest_text() isolates the admission chest text (regex,
reliable); THIS module sends that isolated text to a LOCAL Llama for structured
extraction. No external APIs, no data leaves the box (Ollama at localhost:11434).

Drop-in: exposes extract_findings_llm(chest_text, ...) -> list[Finding], the same
return type as extract.extract_findings, so downstream code (CPT, scoring) is unchanged.

Robustness (each maps to a real failure seen in the data):
  * JSON-only output enforced via Ollama format=json + a strict schema in the prompt.
  * Every returned item is validated against schema.Finding; malformed items are
    dropped and counted, never allowed to poison a CPT.
  * The five parsing challenges are in the prompt as explicit rules + few-shot examples
    built from REAL patterns surfaced in the manual read (bibasilar -> both bases;
    'decreased throughout' -> diminished; comma-jammed multi-finding lines; conjunction
    -scope negation 'no X or Y'; atelectatic/temporal -> uncertain).
  * Optional rule-based CROSS-CHECK: where Llama and the rule engine disagree on a
    finding's presence, the item is flagged confidence-review for a human, rather than
    silently trusting either.
"""
from __future__ import annotations
import json
import urllib.request
from typing import List, Optional

from schema import Finding, SOUND_TYPES
from zones import ALL_16
import extract as _rule   # rule-based engine, used only for the optional cross-check

OLLAMA_URL = "http://localhost:11434/api/generate"
DEFAULT_MODEL = "llama3"

_VALID_ZONES = set(ALL_16) | {"bilateral", "unknown"}

SYSTEM_RULES = """You extract lung auscultation findings from a physical-exam snippet.
Return ONLY a JSON object: {"findings": [ ... ]}. No prose.

Each finding object has exactly these keys:
  sound_type : one of crackle, fine_crackle, coarse_crackle, wheeze, rhonchi,
               diminished, bronchial, stridor, clear, pleural_rub
  qualifier  : one of inspiratory, expiratory, biphasic, atelectatic, positional,
               fine, coarse, or null
  zone       : a zone code, or "bilateral", or "unknown"
  present    : true if the finding is present, false if explicitly negated
  confidence : "high" normally; "uncertain" if atelectatic/positional/temporal
               (resolving, improving, previously noted) or double-negated

RULES (follow all):
0. EMIT NEGATED FINDINGS. Every explicitly-denied sound is its own finding with
   present=false. "no wheezes or rhonchi" = TWO findings (wheeze false, rhonchi false).
   "no wheezes/rhonchi" (slash) = the same. Never drop a negative just because it is
   negative — negatives matter as much as positives. If the text says a sound is absent,
   it MUST appear in the output with present=false.
1. Output one object PER DISTINCT finding. "crackles at the base and wheezes" = TWO.
2. Conjunction-scope negation: "no crackles or wheezes" negates BOTH. "no X, Y, or Z"
   negates all three.
3. "decreased/diminished/reduced ... throughout/bilaterally/at the base" = a
   'diminished' finding (decreased breath sounds), even without the words "breath sounds".
4. Morphology folds into sound_type: "coarse crackles" -> sound_type "coarse_crackle".
   Phase goes in qualifier: "expiratory wheeze" -> qualifier "expiratory".
5. "atelectatic", "likely atelectatic", "positional", "resolving", "improving",
   "previously noted" -> present may be true but confidence MUST be "uncertain".
6. Zones: "right base"/"right lower" -> Z07/Z15; "left base"/"left lower" -> Z08/Z16;
   "bibasilar"/"both bases"/"bilateral bases" -> Z07/Z08/Z15/Z16; "right apex" -> Z01/Z09;
   "left apex" -> Z02/Z10; "right middle lobe" -> Z05; "throughout all lung fields" ->
   all zones; "bilateral"/"bilaterally" with no specific site -> "bilateral"; no site
   stated -> "unknown". If a finding maps to several zones, return them joined by "/",
   e.g. "Z07/Z15". Never invent a site the text did not state.
7. "clear to auscultation"/"CTAB"/"lungs clear" -> one finding sound_type "clear",
   present true. It is not an adventitious finding.

EXAMPLES:
text: "Coarse inspiratory crackles at the right base and diffuse expiratory wheezes bilaterally."
{"findings":[{"sound_type":"coarse_crackle","qualifier":"inspiratory","zone":"Z07/Z15","present":true,"confidence":"high"},{"sound_type":"wheeze","qualifier":"expiratory","zone":"bilateral","present":true,"confidence":"high"}]}

text: "Breath sounds decreased at the left base with no crackles or wheezes appreciated."
{"findings":[{"sound_type":"diminished","qualifier":null,"zone":"Z08/Z16","present":true,"confidence":"high"},{"sound_type":"crackle","qualifier":null,"zone":"Z08/Z16","present":false,"confidence":"high"},{"sound_type":"wheeze","qualifier":null,"zone":"Z08/Z16","present":false,"confidence":"high"}]}

text: "bibasilar crackles, mild expiratory wheeze, decreased throughout."
{"findings":[{"sound_type":"crackle","qualifier":null,"zone":"Z07/Z08/Z15/Z16","present":true,"confidence":"high"},{"sound_type":"wheeze","qualifier":"expiratory","zone":"unknown","present":true,"confidence":"high"},{"sound_type":"diminished","qualifier":null,"zone":"bilateral","present":true,"confidence":"high"}]}

text: "Fine crackles at bilateral bases, likely atelectatic. No wheezes."
{"findings":[{"sound_type":"fine_crackle","qualifier":"atelectatic","zone":"Z07/Z08/Z15/Z16","present":true,"confidence":"uncertain"},{"sound_type":"wheeze","qualifier":null,"zone":"unknown","present":false,"confidence":"high"}]}

text: "decreased breath sounds bases, crackles bibasilarly, no wheezes/rhonchi"
{"findings":[{"sound_type":"diminished","qualifier":null,"zone":"Z07/Z08/Z15/Z16","present":true,"confidence":"high"},{"sound_type":"crackle","qualifier":null,"zone":"Z07/Z08/Z15/Z16","present":true,"confidence":"high"},{"sound_type":"wheeze","qualifier":null,"zone":"unknown","present":false,"confidence":"high"},{"sound_type":"rhonchi","qualifier":null,"zone":"unknown","present":false,"confidence":"high"}]}
"""


def _ollama(prompt: str, *, model: str, url: str, timeout: float, retries: int = 2) -> str:
    body = json.dumps({
        "model": model,
        "prompt": prompt,
        "system": SYSTEM_RULES,
        "stream": False,
        "format": "json",          # forces valid-JSON output from Ollama
        "options": {"temperature": 0.0},
        "keep_alive": "30m",        # keep the model resident between calls
    }).encode()
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read())["response"]
        except Exception as e:      # timeout / transient -> retry
            last = e
    raise last


def warm_up(*, model: str = DEFAULT_MODEL, url: str = OLLAMA_URL, timeout: float = 300.0) -> None:
    """Load the model into GPU memory once, with a generous timeout, so the FIRST real
    extraction doesn't eat the cold-start latency. Call before a batch run."""
    print(f"warming up {model} (loads weights into GPU; first call only)...", flush=True)
    _ollama('text: "clear to auscultation"', model=model, url=url, timeout=timeout, retries=0)
    print("  model resident, ready.", flush=True)


def _validate_zone(z: str) -> str:
    if not z:
        return "unknown"
    if z in _VALID_ZONES:
        return z
    parts = z.split("/")
    if parts and all(p in ALL_16 for p in parts):
        return "/".join(parts)
    return "unknown"


def parse_response(raw: str, *, hadm_id, subject_id, disease, source_section):
    """Turn a raw JSON string from Llama into validated Finding objects.
    Returns (findings, n_dropped)."""
    findings: List[Finding] = []
    dropped = 0
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return findings, 1
    items = obj.get("findings", obj if isinstance(obj, list) else [])
    for it in items:
        try:
            st = str(it.get("sound_type", "")).strip().lower()
            if st not in SOUND_TYPES:
                dropped += 1
                continue
            q = it.get("qualifier")
            q = None if q in (None, "", "null") else str(q).strip().lower()
            conf = str(it.get("confidence", "high")).strip().lower()
            if conf not in ("high", "uncertain", "template_excluded"):
                conf = "high"
            findings.append(Finding(
                hadm_id=hadm_id, subject_id=subject_id, disease_category=disease,
                sound_type=st, qualifier=q,
                zone=_validate_zone(str(it.get("zone", "unknown")).strip()),
                present=bool(it.get("present", True)),
                confidence=conf, source_section=source_section,
            ))
        except (ValueError, AttributeError, TypeError):
            dropped += 1
    return findings, dropped


def extract_findings_llm(
    chest_text: str,
    *,
    hadm_id: str = "TEST",
    subject_id: str = "TEST",
    disease_category: str = "unknown",
    source_section: str = "admission_exam",
    model: str = DEFAULT_MODEL,
    url: str = OLLAMA_URL,
    timeout: float = 180.0,
    cross_check: bool = False,
    recover_negatives: bool = True,
) -> List[Finding]:
    """Drop-in replacement for extract.extract_findings, backed by local Llama."""
    if not chest_text or not chest_text.strip():
        return []
    raw = _ollama(f'text: "{chest_text.strip()}"', model=model, url=url, timeout=timeout)
    findings, _dropped = parse_response(
        raw, hadm_id=hadm_id, subject_id=subject_id,
        disease=disease_category, source_section=source_section)

    if recover_negatives:
        # Safety net for the measured weakness: Llama sometimes omits explicitly-negated
        # findings ('no wheezes/rhonchi'). The rule engine reliably catches negatives via
        # NegEx-style scope. Add any negated finding the rule engine found that the model
        # missed (matching on sound_type + present=False). Never overrides model positives.
        have = {(f.sound_type, f.present) for f in findings}
        for rf in _rule.extract_findings(chest_text, hadm_id=hadm_id, subject_id=subject_id,
                                         disease_category=disease_category,
                                         source_section=source_section):
            if rf.present is False and (rf.sound_type, False) not in have \
                    and (rf.sound_type, True) not in have:
                findings.append(rf)
                have.add((rf.sound_type, False))

    if cross_check:
        rule = _rule.extract_findings(chest_text, hadm_id=hadm_id, subject_id=subject_id,
                                      disease_category=disease_category,
                                      source_section=source_section)
        rule_present = {(f.sound_type, f.present) for f in rule}
        for f in findings:
            key_opp = (f.sound_type, not f.present)
            if key_opp in rule_present and (f.sound_type, f.present) not in rule_present:
                f.confidence = "uncertain"   # models disagree on presence -> flag
    return findings


def ollama_available(url: str = "http://localhost:11434/api/tags", timeout: float = 3.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True
    except Exception:
        return False
