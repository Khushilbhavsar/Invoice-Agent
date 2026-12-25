"""Standard GST rates by invoice date.

A Chartered Accountant must review these rates and the rules in gst_rules.py before real
business use. Some goods have special rates that are not listed, so a rate missing from this
table only gives a warning.
"""

from datetime import date

# Rates are in hundredths of a percent: 1800 means 18%.
_BEFORE_22_SEP_2025 = frozenset({0, 25, 150, 300, 500, 1200, 1800, 2800})
_FROM_22_SEP_2025 = frozenset({0, 25, 150, 300, 500, 1800, 4000})

NEW_RATES_START = date(2025, 9, 22)
TOBACCO_28_ENDS = date(2026, 2, 1)  # the first day without the 28% rate


def is_tobacco(hsn: str | None) -> bool:
    """HSN chapter 24 is tobacco. Pan masala is 2106 90 20 and followed the same dates."""
    return bool(hsn) and hsn.startswith(("24", "21069020"))


def standard_rates(on: date, hsn: str | None = None) -> frozenset[int]:
    if on < NEW_RATES_START:
        return _BEFORE_22_SEP_2025
    if on < TOBACCO_28_ENDS and is_tobacco(hsn):
        return _FROM_22_SEP_2025 | {2800}
    return _FROM_22_SEP_2025
