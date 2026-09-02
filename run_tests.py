#!/usr/bin/env python
"""
Cross-platform test runner. Works in PowerShell, cmd, macOS, Linux:

    python run_tests.py        (Windows)
    python3 run_tests.py       (macOS/Linux)

Uses the SAME interpreter that launched it (sys.executable), so there's no
python/python3 naming problem. No MIMIC data or credentials needed.
"""
import subprocess, sys, os

os.chdir(os.path.dirname(os.path.abspath(__file__)))

SUITES = [
    "tests/test_multifinding.py",     # 4.3 extraction gates
    "tests/negation_testset.py",      # negation / qualifier logic
    "tests/test_sections.py",         # admission vs discharge section detection
    "tests/test_cohort_severity.py",  # cohort / exclusions / severity / eval draw
    "tests/test_cpt.py",              # CPT computation + validity assessment
    "tests/test_extract_llm.py",      # Llama extractor parse/validate (mocked)
    "src/limitations.py",             # known-limitations register renders
    "bn/consolidation_demo.py",       # pgmpy sanity checks
]

fail = 0
for suite in SUITES:
    print(f"=== {suite} ===")
    result = subprocess.run([sys.executable, suite])
    if result.returncode == 0:
        print("  ok\n")
    else:
        print("  FAILED\n")
        fail = 1

print("ALL SUITES PASS" if fail == 0 else "SOME SUITES FAILED")
sys.exit(fail)
