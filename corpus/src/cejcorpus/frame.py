"""Sampling frame: outlets and journalists (nb-01; methodology sections 1-2).

Outlets are public organizations, so ``register_outlets`` works today on a curated
seed. Everything that enumerates or identifies *people* is a stub behind the ingest
gate: discovering bylines and minting journalist IDs create sensitive-tier records,
and ``GOVERNANCE.md`` forbids a journalist-identifier scheme until the blocking items
clear.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from pathlib import Path

import pandas as pd

from . import config as _config
from . import schema, storage, stub

OUTLET_COLUMNS = schema.TABLES["outlets"].column_names()


# === STUB:MANUAL-RETRIEVAL ===  register M2: curate outlets_seed.csv by hand.

def load_outlet_seed(path: Path | str) -> pd.DataFrame:
    """Read a hand-curated ``outlets_seed.csv`` and check it against the schema."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    unknown = set(df.columns) - set(OUTLET_COLUMNS)
    if unknown:
        raise KeyError(f"outlets seed: unknown column(s) {sorted(unknown)}")
    if "outlet_id" not in df or df["outlet_id"].eq("").any() or df["outlet_id"].duplicated().any():
        raise ValueError("outlets seed: outlet_id must be present, non-empty, and unique")
    return df


def register_outlets(db, seed: pd.DataFrame, run_id: str) -> int:
    """Upsert outlet rows (public organizational facts) into ``outlets``."""
    rows = []
    for rec in seed.to_dict(orient="records"):
        row = {k: (None if v == "" else v) for k, v in rec.items() if k != "run_id"}
        if row.get("defunct") is not None:
            row["defunct"] = int(str(row["defunct"]).strip().lower() in ("1", "true", "yes"))
        rows.append(row)
    return storage.upsert(db, "outlets", rows, run_id)


def discover_author_pages(outlet: dict, *, cfg: _config.Config | None = None) -> list[dict]:
    """Enumerate bylines from an outlet's author-archive pages. Stub (M2; ingest gate)."""
    _config.ingest_gate(cfg, "frame.discover_author_pages")
    raise stub("M2", "author-archive discovery needs per-CMS URL patterns curated by hand")


def _as_date(value: date | str) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def coverage_tier(qualifying_dates: Iterable[date | str]) -> str | None:
    """The ``coverage_tier`` of a byline from its qualifying-article dates (codebook C).

    * ``dedicated-beat`` - at least 3 qualifying articles within some rolling 24-month
      window (the third is published before the 24-month anniversary of the first);
    * ``one-off`` - exactly 1 qualifying article in the whole study window;
    * ``occasional`` - anything in between.

    Returns ``None`` for no qualifying articles (not in the frame). Computed, never
    hand-coded; org bylines (``is_org_byline``) get no tier.
    """
    days = sorted(_as_date(d) for d in qualifying_dates)
    if not days:
        return None
    if len(days) == 1:
        return "one-off"
    for first, third in zip(days, days[2:]):
        if (third.year, third.month, third.day) < (first.year + 2, first.month, first.day):
            return "dedicated-beat"
    return "occasional"


# === STUB:MANUAL-RETRIEVAL ===  register M3: curate journalists_seed.csv by hand.

def assign_journalist_id(byline: str, outlet_id: str, *, cfg: _config.Config | None = None
                         ) -> str:
    """Mint a stable journalist ID. Stub (M3; ingest gate; GOVERNANCE.md sensitive tier).

    Disambiguation uses outlet + beat + active dates + co-bylines, never the name alone
    (methodology 4.3); the identifier scheme must ship with its access tier.
    """
    _config.ingest_gate(cfg, "frame.assign_journalist_id")
    raise stub("M3", "journalist identifier scheme not built")
