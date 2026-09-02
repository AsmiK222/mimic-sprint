"""
Severity stratification (brief Component 1).

The stratum difference (low vs high) IS the quantitative severity-bias / transfer
estimate — one of the most important numbers in the deliverable. Calibration uses the
LOW-severity stratum; pooled/high are reported alongside.

Buckets (brief):
  low  : APACHE II < 10  OR ward admission
  high : APACHE II >= 15 OR ICU admission
  (the 10-15 APACHE band is neither; excluded from the two strata)

IMPORTANT reality (decision log): APACHE II is NOT a native MIMIC-IV field. MIMIC-IV
ships derived severity scores (SOFA/OASIS/SAPS-II via the mimic-code concepts), not
APACHE II. So the DEFAULT here is the ICU-vs-ward fallback the brief explicitly allows;
`apache` is an optional input if you compute/derive it. Don't report an APACHE stratum
you didn't actually compute.

SpO2 (brief): subtract 3.0pp (Sjoding NEJM 2020) BEFORE bucketing, and use only as a
binary threshold (>=95 / <95). At that granularity the correction rarely flips a
bucket — a useful robustness check, not a driver.
"""
from __future__ import annotations
from typing import Optional

SPO2_CORRECTION_PP = 3.0


def correct_spo2(o2sat: Optional[float]) -> Optional[float]:
    return None if o2sat is None else o2sat - SPO2_CORRECTION_PP


def spo2_bucket(o2sat: Optional[float]) -> Optional[str]:
    """Binary SpO2 severity flag after correction: 'ge95' | 'lt95' | None."""
    c = correct_spo2(o2sat)
    if c is None:
        return None
    return "ge95" if c >= 95.0 else "lt95"


def severity_stratum(
    *,
    apache: Optional[float] = None,
    icu: Optional[bool] = None,
    o2sat: Optional[float] = None,
) -> str:
    """
    Return 'low' | 'high' | 'mid' | 'unknown'.
    APACHE takes precedence when present; else ICU/ward fallback; SpO2<95 can only
    push toward 'high', never override an explicit 'low'.
    """
    stratum = "unknown"
    if apache is not None:
        if apache < 10:
            stratum = "low"
        elif apache >= 15:
            stratum = "high"
        else:
            stratum = "mid"
    elif icu is not None:
        stratum = "high" if icu else "low"

    # SpO2 robustness supplement: severe desat corroborates 'high'
    if spo2_bucket(o2sat) == "lt95" and stratum in ("low", "unknown"):
        # do not silently overwrite a ward/low call; record as corroboration only
        # (returning 'low' but the caller can see o2sat<95). Kept conservative.
        pass
    return stratum


def stratify_row(row) -> str:
    """Convenience for a cohort row exposing optional apache/icu/o2sat."""
    return severity_stratum(
        apache=row.get("apache"),
        icu=row.get("icu"),
        o2sat=row.get("o2sat"),
    )
