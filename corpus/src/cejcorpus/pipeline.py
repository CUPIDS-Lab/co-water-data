"""Headless entrypoint: ``python -m cejcorpus.pipeline`` (dry-run only for now).

The notebooks are the human-facing pipeline (architecture section 11). This CLI is the
CI dry-run: it loads the config template, builds the schema in an in-memory database,
builds the Stage-A dictionary from the catalog, checks that every notebook is present,
and prints the stage plan with its manual touchpoints. It touches no network and
writes nothing.

``--live`` exists only to refuse: it runs the ingest gate and exits 2 until the
blocking governance items clear (and the stubs are built).
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

from . import config as _config
from . import dictionary, storage


@dataclass(frozen=True)
class Stage:
    notebook: str
    stage: str
    register: tuple[str, ...]      # manual-touchpoint register rows (architecture 13)
    banners: tuple[str, ...]       # STUB banner kinds the notebook carries
    ingests: bool                  # does it bring news content in? (governance gate)


STAGES: tuple[Stage, ...] = (
    Stage("nb-00-config-and-setup", "setup", ("M1",), ("MANUAL-CONFIG",), False),
    Stage("nb-01-build-frame", "retrieval", ("M2", "M3"), ("MANUAL-RETRIEVAL",), True),
    Stage("nb-02-retrieve-articles", "retrieval", ("M4", "M5"), ("MANUAL-RETRIEVAL",), True),
    Stage("nb-03-extract-and-clean", "cleanup", (), (), True),
    Stage("nb-04-build-source-dictionary", "alignment", ("M6",), ("MANUAL-CONFIG",), False),
    Stage("nb-05-detect-citations", "alignment", ("M7",), ("MANUAL-CONFIG",), True),
    Stage("nb-06-archive-cited-links", "alignment", (), (), True),
    Stage("nb-07-verify-and-reliability", "verify", ("M8", "M9"), ("MANUAL-ANALYSIS",), True),
    Stage("nb-08-analyze", "analysis", ("M10",), ("MANUAL-ANALYSIS",), False),
    Stage("nb-09-publish", "publish", ("M11",), ("MANUAL-CONFIG",), False),
)


def dry_run(out=sys.stdout) -> int:
    cfg = _config.load(_config.CONFIG_EXAMPLE_PATH, env_path=_config.ENV_EXAMPLE_PATH,
                       use_environ=False)
    db = storage.connect_sqlite(path=":memory:")
    storage.ensure_schema(db)
    tables = [r[0] for r in db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    src = dictionary.from_catalog(dictionary.load_catalog(_config.CATALOG_PATH))
    missing = [s.notebook for s in STAGES
               if not (_config.NOTEBOOKS_DIR / f"{s.notebook}.ipynb").exists()]
    gate = "cleared" if _config.ingest_cleared(cfg) else "BLOCKED"

    print("cejcorpus dry-run (no network, no writes)", file=out)
    print(f"  schema: {len(tables)} tables ({', '.join(tables)})", file=out)
    print(f"  dictionary: {len(src.rules)} rules over {len(src.source_ids)} catalog sources; "
          f"{len(src.needs_curation)} need curation (M6)", file=out)
    print(f"  ingest gate: {gate} (blocking issues: "
          f"{', '.join(f'#{n}' for n in _config.BLOCKING_ISSUES)})", file=out)
    print("  stages:", file=out)
    for s in STAGES:
        manual = ", ".join(s.register) or "-"
        note = "gated" if s.ingests else "open"
        print(f"    {s.notebook:<32} {s.stage:<10} manual: {manual:<8} {note}", file=out)
    if missing:
        print(f"  MISSING notebooks: {', '.join(missing)}", file=out)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cejcorpus", description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", default=True,
                      help="print the plan and validate the scaffold (default)")
    mode.add_argument("--live", action="store_true", help="refused until the gate clears")
    args = parser.parse_args(argv)
    if args.live:
        try:
            cfg = _config.load()
        except FileNotFoundError as exc:
            print(exc, file=sys.stderr)
            return 2
        try:
            _config.ingest_gate(cfg, "pipeline --live")
        except _config.IngestBlockedError as exc:
            print(exc, file=sys.stderr)
            return 2
        print("pipeline --live: the stages are stubs; run the notebooks in order.",
              file=sys.stderr)
        return 2
    return dry_run()


if __name__ == "__main__":
    sys.exit(main())
