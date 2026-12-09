"""Cleanup: saved pages → three validated tables + provenance.

``co_pipeline_core.clean`` assumes a long time series keyed by
``(source, id, datetime, variable)``; the water-rights tabulation is relational,
so this module keeps its own (small) orchestration and reuses the core's
provenance records. Errors stay durable: a page that fails to parse is logged to
``data/audit/extraction_errors.json`` and the rest of the run continues.

For each endpoint, only the **latest snapshot** (vintage directory) on disk is
read, so a ``--no-fresh`` run never mixes two snapshots in one table.
"""
from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pandas as pd
from co_pipeline_core import personal_info, reference

from water_rights import config, provenance, schema
from water_rights.sources import Artifact


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).isoformat()


def latest_vintage(slug: str) -> str | None:
    root = config.ORIGINAL / slug
    if not root.exists():
        return None
    vintages = sorted(p.name for p in root.iterdir() if p.is_dir())
    return vintages[-1] if vintages else None


def artifacts_on_disk(slug: str) -> list[Artifact]:
    """One Artifact per saved partition in the latest snapshot of ``slug``."""
    vintage = latest_vintage(slug)
    if not vintage:
        return []
    firsts = sorted((config.ORIGINAL / slug / vintage).glob("*_p001.json"))
    manifest = json.loads(config.MANIFEST.read_text()) if config.MANIFEST.exists() else {}
    arts = []
    for f in firsts:
        url = manifest.get(str(f.relative_to(config.ORIGINAL)), {}).get("url", "")
        arts.append(Artifact(slug, vintage, url, f, {"partition": f.name.rsplit("_p", 1)[0]}))
    return arts


def _record_error(source: str, path: Path, err: Exception) -> None:
    errs_path = config.AUDIT / "extraction_errors.json"
    errs = json.loads(errs_path.read_text()) if errs_path.exists() else []
    errs.append({"source": source, "artifact": str(path),
                 "error": f"{type(err).__name__}: {err}", "at": _now()})
    errs_path.parent.mkdir(parents=True, exist_ok=True)
    errs_path.write_text(json.dumps(errs, indent=2))


def with_reference_names(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``division_name`` / ``water_district_name`` from the shared DWR reference
    lookups (``co_pipeline_core.reference``, #122; district numbers are unique
    statewide). A blank, ``0`` or unknown code gets a blank name."""
    div = reference.load("waterdivision")
    wd = reference.load("waterdistrict")
    out = df.copy()
    division = pd.to_numeric(out["division"], errors="coerce").astype("Int64")
    district = pd.to_numeric(out["water_district"], errors="coerce").astype("Int64")
    out["division_name"] = division.map(
        dict(zip(div["division"], div["divisionName"], strict=True))).astype("string")
    out["water_district_name"] = district.map(
        dict(zip(wd["waterDistrict"], wd["waterDistrictName"], strict=True))).astype("string")
    return out


def build_structures(parts: list[pd.DataFrame]) -> pd.DataFrame:
    """Collapse per-row structure attributes to one row per WDID.

    Net-amount rows are preferred over transaction rows (listed first), then the
    most recently modified. If *any* row of a WDID is redacted, the WDID is
    redacted, so a name can't leak through a row with a different type."""
    parts = [p for p in parts if len(p)]
    if not parts:
        return pd.DataFrame(columns=schema.STRUCTURE_COLUMNS)
    df = pd.concat([p.assign(_rank=i) for i, p in enumerate(parts)], ignore_index=True)
    redacted = df.groupby("wdid")["privacy_redacted"].transform("any")
    df = (df.assign(privacy_redacted=redacted)
            .sort_values(["wdid", "_rank", "last_modified"], ascending=[True, True, False],
                         na_position="last")
            .drop_duplicates("wdid", keep="first"))
    red = df["privacy_redacted"].astype(bool)
    df.loc[red, "structure_name"] = pd.NA
    df = personal_info.generalize_coords(df, exempt=~red)   # adds coord_precision_deg
    df["privacy_redacted"] = df["privacy_redacted"].astype("boolean")
    df = with_reference_names(df)
    return df[schema.STRUCTURE_COLUMNS].sort_values("wdid").reset_index(drop=True)


def run(*, sources: list[str] | None = None, fail_on_empty: bool = False,
        write: bool = True) -> dict[str, pd.DataFrame]:
    """Ingest → validate → write. Returns ``{"net_amounts", "transactions",
    "structures", "provenance"}`` frames."""
    errs_path = config.AUDIT / "extraction_errors.json"
    if errs_path.exists():
        errs_path.unlink()
    facts: dict[str, list[pd.DataFrame]] = {"dwr_netamount": [], "dwr_transaction": []}
    structs: dict[str, list[pd.DataFrame]] = {"dwr_netamount": [], "dwr_transaction": []}
    prov: list[provenance.ProvenanceRecord] = []
    now = _now()
    for slug, src in config.get_sources().items():
        if sources and slug not in sources:
            continue
        for art in artifacts_on_disk(slug):
            pages = art.pages_on_disk()
            try:
                f, s = src.ingest(art)
                facts[slug].append(f)
                structs[slug].append(s)
                quality, notes = "clean", ""
            except Exception as err:  # noqa: BLE001 — durable, not fatal
                _record_error(slug, art.local_path, err)
                quality, notes = "degraded", f"parse failed: {type(err).__name__}"
            for n, page in enumerate(pages, start=1):
                prov.append(provenance.ProvenanceRecord(
                    source=slug, vintage=art.vintage,
                    source_url=art.page_url(n) if art.url else "",
                    retrieved_at=now, sha256=provenance.sha256_file(page),
                    extraction_quality=quality,
                    extraction_notes=(notes or "minimized at collection (#93): fields= "
                                      "list; well names dropped, well coordinates "
                                      "rounded to 0.01 deg"),
                    parser_module=f"water_rights.parsers.{src.parser}",
                    source_license=src.license))

    def _cat(frames, cols, key):
        frames = [f for f in frames if len(f)]
        if not frames:
            return pd.DataFrame(columns=cols)
        df = pd.concat(frames, ignore_index=True)
        # paging can repeat a row at a page boundary if the table shifts mid-pull
        return df.drop_duplicates(key, keep="last").sort_values(key).reset_index(drop=True)

    net = _cat(facts["dwr_netamount"], schema.NET_AMOUNT_COLUMNS, "right_id")
    tx = _cat(facts["dwr_transaction"], schema.TRANSACTION_COLUMNS, "transaction_id")
    net = schema.validate_net_amounts(net)
    tx = schema.validate_transactions(tx)
    st = schema.validate_structures(
        build_structures(structs["dwr_netamount"] + structs["dwr_transaction"]))

    if fail_on_empty and net.empty and tx.empty:
        raise RuntimeError("clean.run produced zero rows — likely a layout/endpoint regression.")

    prov_df = pd.DataFrame([p.__dict__ for p in prov], columns=provenance.PROVENANCE_COLUMNS)
    if write:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        net.to_csv(config.NET_AMOUNTS_CSV, index=False)
        tx.to_csv(config.TRANSACTIONS_CSV, index=False)
        st.to_csv(config.STRUCTURES_CSV, index=False)
        prov_df.to_csv(config.PROVENANCE_CSV, index=False)
    return {"net_amounts": net, "transactions": tx, "structures": st, "provenance": prov_df}
