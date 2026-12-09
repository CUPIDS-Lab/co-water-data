"""Agreement and detector metrics (nb-07; methodology 4.2 and 4.5).

Both measures are stubs in this scaffold, built under their own issues:

* ``krippendorff_alpha`` - inter-coder reliability, issue #34;
* ``precision_recall`` - detector validation against a gold standard, issue #35.

The human coding they measure (register M8) and adjudication (M9) are irreducibly
manual; this module only computes.
"""
from __future__ import annotations

from . import stub

# === STUB:MANUAL-ANALYSIS ===  register M8/M9: human double-coding and adjudication.

def krippendorff_alpha(coding, *, level: str = "nominal") -> float:
    """Krippendorff's alpha over a units x coders table. Stub (#34)."""
    raise stub("M8", "Krippendorff's alpha is tracked in issue #34")


def precision_recall(auto, gold) -> dict:
    """Precision / recall / F1 of detector output vs. the gold standard. Stub (#35)."""
    raise stub("M8", "detector validation is tracked in issue #35")
