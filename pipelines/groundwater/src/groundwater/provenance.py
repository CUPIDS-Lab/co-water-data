"""Re-export the shared provenance module (``co_pipeline_core.provenance``)."""
from co_pipeline_core.provenance import (  # noqa: F401  (intentional re-export)
    PROVENANCE_COLUMNS,
    ProvenanceRecord,
    sha256_file,
    write,
)
