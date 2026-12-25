import pytest

from app.nse_lot_sizes import parse_nse_lot_csv


def test_parse_nse_permitted_lots_by_symbol_and_expiry():
    report = "SYMBOL,DEC-26,JAN-27\nNIFTY,65,65\nBANKNIFTY,30,30\n"
    assert parse_nse_lot_csv(report, "NIFTY", "DEC-26") == 65
    assert parse_nse_lot_csv(report, "banknifty", "JAN-27") == 30


def test_nse_lot_parser_rejects_missing_expiry_or_symbol():
    report = "SYMBOL,DEC-26\nNIFTY,65\n"
    with pytest.raises(ValueError, match="expiry"):
        parse_nse_lot_csv(report, "NIFTY", "FEB-27")
    with pytest.raises(ValueError, match="symbol"):
        parse_nse_lot_csv(report, "BANKNIFTY", "DEC-26")


def test_nse_lot_parser_rejects_unrecognized_or_empty_report():
    with pytest.raises(ValueError, match="empty"):
        parse_nse_lot_csv("", "NIFTY", "DEC-26")
    with pytest.raises(ValueError, match="format"):
        parse_nse_lot_csv("name,qty\nNIFTY,65\n", "NIFTY", "DEC-26")
