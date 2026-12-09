"""cejcorpus - the Colorado environmental journalism corpus pipeline (stub scaffold).

Implements the package half of ``context/architecture.md``: notebooks under
``corpus/notebooks/`` are thin orchestration, and the reusable machinery lives here
so it can be tested with pytest.

**Status: stubs.** Functions that need a credential, a human decision, or that would
ingest article text or journalist records raise ``NotImplementedError`` (or
``config.IngestBlockedError``) with a pointer to the manual-touchpoints register
(architecture section 13). Nothing in this package retrieves news content until the
blocking governance items (#32-#36, #83) are cleared.
"""

__version__ = "0.1.0"

STUB_REGISTER = "context/architecture.md section 13"


def stub(register_id: str | None, what: str) -> NotImplementedError:
    """Build the standard stub error, pointing at a register row (M1-M11).

    ``register_id`` is ``None`` for automated stages that are simply not built yet.
    """
    where = f"register row {register_id}" if register_id else "not a manual touchpoint"
    return NotImplementedError(f"STUB - {what}. See {STUB_REGISTER} ({where}).")
