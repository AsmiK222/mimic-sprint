#!/usr/bin/env bash
# Run every test suite. No MIMIC data or credentials needed — all logic is verified
# against the brief's sanctioned test cases and synthetic MIMIC-style fixtures.
set -u
cd "$(dirname "$0")"
find . -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null

fail=0
run () {
  echo "=== $1 ==="
  if python3 "$1"; then echo "  ok"; else echo "  FAILED"; fail=1; fi
  echo
}

run tests/test_multifinding.py      # §4.3 extraction gates
run tests/negation_testset.py       # negation / qualifier logic
run tests/test_sections.py          # admission vs discharge section detection
run tests/test_cohort_severity.py   # cohort / exclusions / severity / eval draw
run bn/consolidation_demo.py        # pgmpy sanity checks

if [ "$fail" -eq 0 ]; then echo "ALL SUITES PASS"; else echo "SOME SUITES FAILED"; fi
exit $fail
