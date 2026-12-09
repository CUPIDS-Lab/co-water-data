"""Payload checks: an error page can never be saved as a reference table or zip."""
from pathlib import Path

import pytest

from dwr_reference import fetch, sources


def _art(source):
    return sources.Artifact(source=source, name="x", url="https://example.invalid/x",
                            local_path=Path("x"), license="")


def test_gis_payload_must_be_a_zip():
    with pytest.raises(ValueError, match="not a zip"):
        fetch.check_payload(_art(sources.GIS), b"<!doctype html><title>CrushFTP</title>")
    fetch.check_payload(_art(sources.GIS), b"PK\x03\x04rest-of-zip")


def test_rest_payload_must_be_a_result_list():
    with pytest.raises(ValueError):
        fetch.check_payload(_art(sources.REST), b"Error: Exceeded Daily Data Limit")
    with pytest.raises(ValueError):
        fetch.check_payload(_art(sources.REST), b'{"Message": "error"}')
    fetch.check_payload(_art(sources.REST), b'{"ResultCount": 0, "ResultList": []}')
