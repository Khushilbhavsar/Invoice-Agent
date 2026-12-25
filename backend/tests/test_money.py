import pytest

from app.money import format_inr, format_rate, to_paise, to_quantity, to_rate


@pytest.mark.parametrize(
    ("text", "paise"),
    [
        ("10,000.00", 1_000_000),
        ("₹1,23,456.00", 12_345_600),
        ("Rs. 1,900/-", 190_000),
        ("Rs 0.10", 10),
        ("-0.40", -40),
        ("(50.00)", -5_000),
        ("0.125", 13),  # half a paisa rounds up
        ("0", 0),
        ("", None),
        (None, None),
        ("N/A", None),
        ("12-13", None),
    ],
)
def test_reads_amounts(text, paise):
    assert to_paise(text) == paise


def test_adding_paise_is_exact():
    # With floats, 0.1 + 0.2 is 0.30000000000000004.
    assert to_paise("0.1") + to_paise("0.2") == to_paise("0.3")


@pytest.mark.parametrize(("text", "rate"), [("18%", 1800), ("0.25", 25), ("5 %", 500), ("x", None)])
def test_reads_rates(text, rate):
    assert to_rate(text) == rate


@pytest.mark.parametrize(
    ("text", "quantity"),
    [("10", "10"), ("2.50", "2.5"), ("12 Nos", "12"), ("1,000 kg", "1000"), ("Nos", None)],
)
def test_reads_quantities(text, quantity):
    assert to_quantity(text) == quantity


@pytest.mark.parametrize(
    ("paise", "text"),
    [
        (12_345_600, "₹1,23,456.00"),
        (1_234_567_890, "₹1,23,45,678.90"),
        (100_000, "₹1,000.00"),
        (99_999, "₹999.99"),
        (5, "₹0.05"),
        (-40, "-₹0.40"),
    ],
)
def test_formats_rupees_the_indian_way(paise, text):
    assert format_inr(paise) == text


@pytest.mark.parametrize(("rate", "text"), [(1800, "18%"), (25, "0.25%"), (4000, "40%"), (0, "0%")])
def test_formats_rates(rate, text):
    assert format_rate(rate) == text
