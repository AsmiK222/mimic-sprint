#!/usr/bin/env python
"""
Smoke-test the LIVE Llama extractor against known sentences. Run this ONCE after
Ollama is up, before any full extraction, to confirm the model + prompt behave.

    python llm_smoke.py

Uses only fabricated/spec sentences (no patient data). If these look right, the
extractor is ready to point at real chest text.
"""
import sys, os
_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if not os.path.isdir(_SRC):
    sys.exit("ERROR: run from inside treble_respire (src/ not found).")
sys.path.insert(0, _SRC)

from extract_llm import extract_findings_llm, ollama_available, warm_up

CASES = [
    "Coarse inspiratory crackles at the right base and diffuse expiratory wheezes bilaterally.",
    "Breath sounds decreased at the left base with no crackles or wheezes appreciated.",
    "bibasilar crackles, mild expiratory wheeze, decreased throughout.",
    "Fine crackles at bilateral bases, likely atelectatic. No wheezes.",
    "Clear to auscultation bilaterally.",
]

def main():
    if not ollama_available():
        sys.exit("ERROR: Ollama not reachable at localhost:11434. Is the service running?\n"
                 "  check:  ollama list")
    print("Ollama reachable.")
    warm_up()
    print("Sending test sentences...\n")
    for text in CASES:
        print(f'TEXT: {text}')
        try:
            fs = extract_findings_llm(text, disease_category="test")
        except Exception as e:
            print(f"  ERROR calling model: {e}\n"); continue
        for f in fs:
            print(f"   {f.sound_type:<15} qual={str(f.qualifier):<11} "
                  f"zone={f.zone:<18} present={f.present!s:<5} conf={f.confidence}")
        print()
    print("If these match expectations (2, 3, 3, 2, 1 findings respectively, correct "
          "negation and zones), the extractor is ready. Send me this output to confirm.")

if __name__ == "__main__":
    main()
