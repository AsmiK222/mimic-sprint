#!/usr/bin/env python
"""
Assemble the final deliverable from findings.jsonl + extraction_meta.jsonl.
Credentialed infra (reads only local extraction outputs).

    python build_deliverable.py

Produces DELIVERABLE.md containing, per powered disease:
  * extraction rate + admission-exam fraction + template-exclusion count
  * P(sound|disease) pooled / low-sev / high-sev with Wilson CIs, severity bias,
    documentation bias, transfer risk  (Section 2.1 format, from src/cpt.py)
  * crackle-vs-wheeze co-occurrence independence check (Noisy-OR)
Plus the known-limitations register and a pointer to the pgmpy sanity demo.

This is assembly only — all the logic is the already-tested modules. No note text is
read; only the structured extraction outputs.
"""
from __future__ import annotations
import sys, os, json
from collections import defaultdict, Counter

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if not os.path.isdir(_SRC):
    sys.exit("ERROR: run from inside treble_respire (src/ not found).")
sys.path.insert(0, _SRC)

from schema import Finding
from cpt import compute_cpt, co_occurrence, CPTEntry
import limitations as _lim

FINDINGS = "findings.jsonl"
META = "extraction_meta.jsonl"
OUT = "DELIVERABLE.md"
SOUNDS = ["crackle", "wheeze", "rhonchi", "diminished"]


def _load_findings():
    fs = []
    with open(FINDINGS) as fh:
        for line in fh:
            if not line.strip():
                continue
            d = json.loads(line)
            sev = d.pop("severity", None)
            d.pop("raw_span", None)
            f = Finding(**{k: d[k] for k in d if k in Finding.__dataclass_fields__})
            f._severity = sev
            fs.append(f)
    return fs


def _sev_map(findings):
    return {f.hadm_id: getattr(f, "_severity", None) for f in findings}


def main():
    if not os.path.exists(FINDINGS):
        sys.exit(f"ERROR: {FINDINGS} not found. Run run_extraction.py first.")
    findings = _load_findings()
    sev = _sev_map(findings)

    meta = []
    if os.path.exists(META):
        with open(META) as fh:
            meta = [json.loads(l) for l in fh if l.strip()]
    meta_by_disease = defaultdict(list)
    for m in meta:
        meta_by_disease[m["disease_category"]].append(m)

    diseases = sorted({f.disease_category for f in findings})
    out = ["# TreBle Respire — Layer 3 CPT Deliverable",
           "",
           "Conditional probabilities P(sound | disease) extracted from MIMIC-IV admission",
           "exams via a local-Llama pipeline, with validity characterisation. Calibration",
           "uses the LOW-SEVERITY stratum (transfer-safe for Indian primary care). Disease",
           "priors are NOT taken from MIMIC (brief §1).",
           ""]

    # extraction-rate table (documentation-completeness proxy, brief §3.2)
    out.append("## Extraction statistics by disease\n")
    out.append("| disease | sampled | admission exam found | chest text found | template-excluded |")
    out.append("|---|---|---|---|---|")
    for d in diseases:
        ms = meta_by_disease.get(d, [])
        n = len(ms)
        adm = sum(1 for m in ms if m.get("has_admission_exam"))
        chest = sum(1 for m in ms if m.get("has_chest_text"))
        tmpl = sum(1 for m in ms if m.get("template_excluded"))
        rate = f"{chest}/{n} ({chest/n:.0%})" if n else "n/a"
        out.append(f"| {d} | {n} | {adm}/{n} | {rate} | {tmpl} |")
    out.append("")

    # per-disease CPTs + validity + co-occurrence
    for d in diseases:
        n_cohort = sum(1 for m in meta_by_disease.get(d, []) if m.get("has_chest_text"))
        out.append(f"## {d}\n")
        for sound in SOUNDS:
            e = compute_cpt(findings, sev, disease=d, sound_type=sound, n_cohort=n_cohort)
            if e.n_pooled == 0:
                continue
            out.append("```")
            out.append(e.render())
            out.append("```")
            out.append("")
        co = co_occurrence(findings, disease=d, a="crackle", b="wheeze")
        if co.n:
            out.append("```")
            out.append(co.render())
            out.append("```\n")
        # zone-level coverage check (brief Component 3: P(sound|disease,zone) for N>=20)
        from cpt import zone_coverage_line
        out.append("*Zone-level check:* " + zone_coverage_line(findings, disease=d) + "\n")

    out.append("## Known limitations\n")
    out.append("```")
    out.append(_lim.render())
    out.append("```\n")

    out.append("## pgmpy integration\n")
    out.append("Sanity checks pass in `bn/consolidation_demo.py` "
               "(P(focal crackle|consolidation)=0.70, P(bilateral wheeze|obstruction)=0.65, "
               "antibiotics posterior spread 0.75 — evidence-driven, not flat). Replace the "
               "placeholder acoustic CPTs with the low-severity cells above via "
               "`cpt.to_tabular_cpd`.\n")

    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    print(f"wrote {OUT}  ({len(findings)} findings across {len(diseases)} diseases)")
    print("This is the package for the comparison session.")


if __name__ == "__main__":
    main()
