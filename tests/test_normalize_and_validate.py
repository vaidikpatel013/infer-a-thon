"""Unit tests for Indian number/unit normalizer (30+ phrases) and validators."""

from __future__ import annotations

from decimal import Decimal

import pytest

from munim.normalize import (
    extract_amounts_from_text,
    format_inr,
    normalize_digits,
    normalize_unit,
    parse_indian_amount,
)
from munim.validate import check_arithmetic, validate_gstin, validate_ifsc
from scripts.seed import make_fictional_gstin


@pytest.mark.parametrize(
    "phrase,expected",
    [
        ("40000", "40000.00"),
        ("47,200", "47200.00"),
        ("₹47,200", "47200.00"),
        ("Rs. 47,200/-", "47200.00"),
        ("INR 3,40,000", "340000.00"),
        ("१८,५००", "18500.00"),
        ("४७२००", "47200.00"),
        ("25k", "25000.00"),
        ("18K", "18000.00"),
        ("1.5 lakh", "150000.00"),
        ("2 lakh", "200000.00"),
        ("1.25 lac", "125000.00"),
        ("1 crore", "10000000.00"),
        ("chalis hazaar", "40000.00"),
        ("चाळीस हजार", "40000.00"),
        ("चालीस हजार", "40000.00"),
        ("18 hazaar", "18000.00"),
        ("१८ हजार", "18000.00"),
        ("पन्नास हजार", "50000.00"),
        ("pachas hazaar", "50000.00"),
        ("bees hazaar", "20000.00"),
        ("वीस हजार", "20000.00"),
        ("tees hazaar", "30000.00"),
        ("तीस हजार", "30000.00"),
        ("ek lakh", "100000.00"),
        ("एक लाख", "100000.00"),
        ("don lakh", "200000.00"),
        ("दोन लाख", "200000.00"),
        ("dedh lakh", "150000.00"),
        ("दीड लाख", "150000.00"),
        ("dhai lakh", "250000.00"),
        ("अडीच लाख", "250000.00"),
        ("sadhe chaar hazaar", "4500.00"),
        ("साडे चार हजार", "4500.00"),
        ("paanch sau", "500.00"),
        ("पाचशे", None),  # unspaced compound not in table -> None safely
    ],
)
def test_indian_number_phrases(phrase, expected):
    res = parse_indian_amount(phrase)
    if expected is None:
        assert res is None
    else:
        assert res == Decimal(expected)


@pytest.mark.parametrize(
    "raw_unit,expected",
    [
        ("नग", "pcs"),
        ("nag", "pcs"),
        ("nos", "pcs"),
        ("bori", "bag"),
        ("बोरी", "bag"),
        ("kg", "kg"),
        ("किलो", "kg"),
        ("ltr", "ltr"),
        ("लिटर", "ltr"),
        ("खोके", "pcs"),
    ],
)
def test_unit_normalizer(raw_unit, expected):
    assert normalize_unit(raw_unit) == expected


def test_extract_amounts_and_format():
    found = extract_amounts_from_text("Patil Engg ka bill, 18 hazaar aur ₹47,200")
    vals = {item["normalised"] for item in found}
    assert "18000.00" in vals
    assert "47200.00" in vals
    assert format_inr(Decimal("480000.00")) == "₹4,80,000.00"
    assert normalize_digits("१२३४५") == "12345"


def test_gstin_and_ifsc_validators():
    valid_g = make_fictional_gstin("AABCS1001A", state="27")
    assert validate_gstin(valid_g, expected_state="27")["valid"] is True
    assert validate_gstin(valid_g, expected_state="24")["reason"] == "state_mismatch"
    bad_g = valid_g[:-1] + ("0" if valid_g[-1] != "0" else "1")
    assert validate_gstin(bad_g)["reason"] == "checksum_mismatch"
    assert validate_ifsc("HDFC0001001")["valid"] is True
    assert validate_ifsc("INVALID123")["valid"] is False


def test_arithmetic_validator():
    lines = [{"qty": 800, "rate": "50.00", "tax_pct": 18.0}]
    assert check_arithmetic(lines, Decimal("47200.00"))["ok"] is True
    assert check_arithmetic(lines, Decimal("47200.50"))["ok"] is True
    assert check_arithmetic(lines, Decimal("49000.00"))["ok"] is False
