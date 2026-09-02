"""
Wilson score confidence interval + CPT-cell formatting.

Every CPT cell in the deliverable needs N and a 95% Wilson CI (brief 2.1). Wilson
(not normal approximation) because auscultation cell counts are often small and
proportions near 0/1, where the normal interval misbehaves.
"""
from __future__ import annotations
import math
from dataclasses import dataclass

Z95 = 1.959963985


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float, float]:
    """Return (p_hat, lo, hi) Wilson score interval. n==0 -> (0, 0, 1)."""
    if n == 0:
        return 0.0, 0.0, 1.0
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return p, max(0.0, center - half), min(1.0, center + half)


@dataclass
class CPTCell:
    label: str
    k: int
    n: int

    @property
    def stats(self):
        return wilson(self.k, self.n)

    @property
    def ci_width(self) -> float:
        _, lo, hi = self.stats
        return hi - lo

    def render(self) -> str:
        p, lo, hi = self.stats
        flag = "  <-- N<20, unstable" if self.n < 20 else ""
        return f"{self.label:<22}: {p:.2f}  [95% CI: {lo:.2f}-{hi:.2f}, N={self.n}]{flag}"


if __name__ == "__main__":
    # sanity: matches the brief's worked example scale (pneumonia crackle, N=142)
    for k, n, lbl in [(92, 142, "p_present_pooled"), (29, 61, "p_present_low_sev"),
                      (64, 81, "p_present_high_sev"), (3, 7, "tiny_cell")]:
        print(CPTCell(lbl, k, n).render())
