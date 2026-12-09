"""Payload checks: an error body can never be saved as a dam table."""
import pytest

from dam_safety import fetch


def test_daily_limit_body_is_an_error_not_data():
    with pytest.raises(RuntimeError, match="daily limit"):
        fetch.check_rest_payload("jurisdictional", b'"Error: Exceeded Daily Data Limit"')
    with pytest.raises(ValueError):
        fetch.check_rest_payload("jurisdictional", b'{"Message": "error"}')
    with pytest.raises(ValueError):
        fetch.check_rest_payload("jurisdictional", b"<html>")
    assert fetch.check_rest_payload("x", b'{"ResultCount": 0, "ResultList": []}')["ResultList"] == []
