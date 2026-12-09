"""Configuration, paths, run IDs, and the governance ingest gate.

Two files configure a run (architecture section 9), both git-ignored with committed
templates:

* ``config.yaml`` - non-secret settings (copy ``config.example.yaml``);
* ``.env`` - secrets (copy ``.env.example``).

``load()`` reads both without touching ``os.environ``; ``require()`` fails fast and
names every missing key. ``ingest_gate()`` refuses any stage that would bring article
text or journalist records into the project until every blocking governance issue is
recorded as cleared in ``config.yaml``.
"""
from __future__ import annotations

import os
import secrets as _secrets
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from catalog_match import latest_catalog_path
from dotenv import dotenv_values

PROJECT_DIR = Path(__file__).resolve().parents[2]          # corpus/
REPO_DIR = PROJECT_DIR.parent
DATA_DIR = PROJECT_DIR / "data"
ORIGINAL_DIR = DATA_DIR / "original"
PROCESSED_DIR = DATA_DIR / "processed"
AUDIT_DIR = DATA_DIR / "audit"
LOOKUPS_DIR = DATA_DIR / "lookups"
NOTEBOOKS_DIR = PROJECT_DIR / "notebooks"
CONFIG_PATH = PROJECT_DIR / "config.yaml"
CONFIG_EXAMPLE_PATH = PROJECT_DIR / "config.example.yaml"
ENV_PATH = PROJECT_DIR / ".env"
ENV_EXAMPLE_PATH = PROJECT_DIR / ".env.example"
# The curated 56-source catalog is a read-only planning input (never edited in place).
# Each vintage is a new dated file, colorado_environmental_data_sources.<YYYY-MM-DD>.json;
# read the newest one (docs/reference/DATA-DICTIONARY.md). tools/catalog owns the
# vintage-naming rule, so the corpus and catalog-ci always pick the same file (#130).
CATALOG_PATH = latest_catalog_path(REPO_DIR / "docs" / "planning")

USER_AGENT = ("co-water-data/1.0 (research data pipeline; "
              "https://github.com/CUPIDS-Lab/co-water-data)")

# Issues that must be closed before any article text or journalist record is ingested
# (the `blocking` GitHub issues; GOVERNANCE.md sensitive tier).
BLOCKING_ISSUES: tuple[int, ...] = (32, 33, 34, 35, 36, 83)

# Secrets each stage needs (architecture section 9). Names only - never values.
REQUIRED_SECRETS: dict[str, tuple[str, ...]] = {
    "storage": ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"),
    "retrieve": ("MEDIACLOUD_API_KEY",),
    "detect": ("LLM_BASE_URL",),
}


class MissingConfigError(KeyError):
    """A required setting or secret is absent (register row M1)."""


class IngestBlockedError(RuntimeError):
    """A stage would ingest news content before the governance gate has cleared."""


@dataclass
class Config:
    settings: dict[str, Any] = field(default_factory=dict)
    secrets: dict[str, str] = field(default_factory=dict)
    source: Path | None = None

    def get(self, dotted: str, default: Any = None) -> Any:
        """Read a nested setting by dotted path, e.g. ``cfg.get("llm.model")``."""
        node: Any = self.settings
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


def load(config_path: Path | str | None = None, env_path: Path | str | None = None,
         *, use_environ: bool = True) -> Config:
    """Load ``config.yaml`` + ``.env`` (``# === STUB:MANUAL-CONFIG ===``, register M1).

    Secrets come from ``.env``; when ``use_environ`` is true, a variable already set in
    the process environment overrides the file (CI secrets). Raises
    ``FileNotFoundError`` with the copy-the-template instruction if no config exists.
    """
    path = Path(config_path) if config_path else CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Copy config.example.yaml to config.yaml and edit it "
            "(register row M1)."
        )
    with open(path, encoding="utf-8") as fh:
        settings = yaml.safe_load(fh) or {}
    env_file = Path(env_path) if env_path else ENV_PATH
    found = {k: v for k, v in dotenv_values(env_file).items() if v} if env_file.exists() else {}
    if use_environ:
        for key in {k for keys in REQUIRED_SECRETS.values() for k in keys} | set(found):
            if os.environ.get(key):
                found[key] = os.environ[key]
    return Config(settings=settings, secrets=found, source=path)


def require(cfg: Config, keys: Iterable[str]) -> None:
    """Fail fast, naming every missing key.

    UPPER_CASE keys are secrets (``.env``); anything else is a dotted setting path in
    ``config.yaml`` (e.g. ``llm.model``). Empty values count as missing.
    """
    def present(key: str) -> bool:
        value = cfg.secrets.get(key) if key.isupper() else cfg.get(key)
        return value not in (None, "")

    missing = [k for k in keys if not present(k)]
    if missing:
        raise MissingConfigError(
            f"missing required config: {', '.join(missing)}. Fill .env / config.yaml "
            "(register row M1)."
        )


def require_stage(cfg: Config, stage: str) -> None:
    """``require`` the secrets a stage needs (see ``REQUIRED_SECRETS``)."""
    require(cfg, REQUIRED_SECRETS.get(stage, ()))


def new_run_id(now: datetime | None = None) -> str:
    """Mint a run ID: ``corpus-YYYYMMDDTHHMMSSZ-<6 hex>``, stamped on every row a run writes."""
    now = (now or datetime.now(UTC)).astimezone(UTC)
    return f"corpus-{now:%Y%m%dT%H%M%SZ}-{_secrets.token_hex(3)}"


def ingest_cleared(cfg: Config | None) -> bool:
    """True only if ``governance.cleared_issues`` lists every blocking issue."""
    if cfg is None:
        return False
    cleared = {int(i) for i in (cfg.get("governance.cleared_issues") or [])}
    return set(BLOCKING_ISSUES) <= cleared


def ingest_gate(cfg: Config | None, stage: str) -> None:
    """Refuse a stage that would ingest article text or journalist records.

    Clearing the gate is a human governance decision: close #32-#36 and #83, record
    it in ``docs/reference/decision-log.md``, then list the issues under
    ``governance.cleared_issues`` in ``config.yaml``.
    """
    if not ingest_cleared(cfg):
        cleared = set() if cfg is None else {int(i) for i in (cfg.get("governance.cleared_issues")
                                                              or [])}
        open_items = ", ".join(f"#{n}" for n in BLOCKING_ISSUES if n not in cleared)
        raise IngestBlockedError(
            f"{stage}: ingesting article text or journalist records is blocked until the "
            f"governance items are cleared ({open_items}). See docs/governance/GOVERNANCE.md "
            "(sensitive tier) and the open `blocking` issues on GitHub."
        )
