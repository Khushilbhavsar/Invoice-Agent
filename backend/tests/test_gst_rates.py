from datetime import date

import pytest

from app.checks.gst_rates import standard_rates


@pytest.mark.parametrize(
    ("on", "rate", "hsn", "standard"),
    [
        # The day before and the day of the September 2025 change.
        (date(2025, 9, 21), 1200, None, True),
        (date(2025, 9, 22), 1200, None, False),
        (date(2025, 9, 21), 2800, None, True),
        (date(2025, 9, 22), 2800, None, False),
        (date(2025, 9, 21), 4000, None, False),
        (date(2025, 9, 22), 4000, None, True),
        # Tobacco kept 28% until 31 January 2026.
        (date(2026, 1, 31), 2800, "2402", True),
        (date(2026, 1, 31), 2800, "21069020", True),
        (date(2026, 1, 31), 2800, "7326", False),
        (date(2026, 2, 1), 2800, "2402", False),
        (date(2026, 2, 1), 4000, "2402", True),
    ],
)
def test_rates_around_each_change(on, rate, hsn, standard):
    assert (rate in standard_rates(on, hsn)) is standard


@pytest.mark.parametrize("on", [date(2020, 1, 1), date(2025, 12, 1), date(2026, 6, 1)])
def test_rates_that_never_changed(on):
    assert {0, 25, 150, 300, 500, 1800} <= standard_rates(on)
