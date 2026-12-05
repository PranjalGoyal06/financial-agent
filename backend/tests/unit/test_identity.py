import pytest
from app.instruments.identity import base_ticker, exchange_of, to_symbol


@pytest.mark.parametrize("raw,exchange,expected", [
    ("reliance", None, "RELIANCE.NS"),
    ("RELIANCE", "BSE", "RELIANCE.BO"),
    ("RELIANCE.NS", "BSE", "RELIANCE.NS"),      # explicit suffix wins
    ("  $infy ", None, "INFY.NS"),               # chat chips
    ("TATAMOTORS", None, "TMPV.NS"),             # renamed listing
    ("TATAMOTORS.BO", None, "TMPV.BO"),
    ("^nsei", None, "^NSEI"),
    ("BAJAJ-AUTO", None, "BAJAJ-AUTO.NS"),
])
def test_to_symbol(raw, exchange, expected):
    assert to_symbol(raw, exchange) == expected


def test_to_symbol_is_idempotent():
    assert to_symbol(to_symbol("hdfcbank")) == "HDFCBANK.NS"


def test_base_and_exchange():
    assert base_ticker("RELIANCE.BO") == "RELIANCE"
    assert exchange_of("RELIANCE.BO") == "BSE"
    assert exchange_of("^NSEI") == "INDEX"


def test_empty_is_rejected():
    with pytest.raises(ValueError):
        to_symbol("  ")
