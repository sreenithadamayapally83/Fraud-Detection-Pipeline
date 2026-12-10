"""
Unit Tests for Transaction Anomaly Detection Logic & Log Parser
"""
import pytest
from src.pipeline import determine_risk, parse_line


def test_critical_latency():
    assert determine_risk(185, "SUCCESS") == "CRITICAL"


def test_rejected_status():
    assert determine_risk(50, "REJECTED") == "CRITICAL"


def test_safe_transaction():
    assert determine_risk(100, "SUCCESS") == "SAFE"


def test_threshold_latency():
    assert determine_risk(180, "SUCCESS") == "SAFE"


def test_parse_valid_line():
    rec = parse_line("TXNID:236842 | STATUS:REJECTED | LATENCY:92ms", "2026-12-10T00:00:00+00:00")
    assert rec["txn_id"] == 236842
    assert rec["status"] == "REJECTED"
    assert rec["latency_ms"] == 92


def test_parse_malformed_line_raises():
    with pytest.raises(ValueError):
        parse_line("CORRUPTED_ROW_WITHOUT_FIELDS", "2026-12-10T00:00:00+00:00")