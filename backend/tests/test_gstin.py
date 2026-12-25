import pytest

from app.checks.gstin import check_digit, has_valid_check_digit, has_valid_format

VALID = [
    "24AAACS0000A1ZM",
    "24AADCK0000C1ZN",
    "27AABCM0000B1ZJ",
    "29AAECB0000D1ZJ",
    "24AAFCV0000E1Z6",
]


@pytest.mark.parametrize("gstin", VALID)
def test_valid_gstins(gstin):
    assert has_valid_format(gstin)
    assert has_valid_check_digit(gstin)
    assert check_digit(gstin[:14]) == gstin[14]


def test_wrong_check_digit():
    assert has_valid_format("24AAACS0000A1ZK")
    assert not has_valid_check_digit("24AAACS0000A1ZK")


@pytest.mark.parametrize(
    "gstin",
    [
        "",
        "24AAACS0000A1Z",  # too short
        "24AAACS0000A1ZMM",  # too long
        "24aaacs0000a1zm",  # small letters
        "24AAACS0000A1YM",  # the 14th character must be Z
        "24AAACS0000A0ZM",  # the 13th character cannot be 0
        "00AAACS0000A1ZM",  # no such state
        "39AAACS0000A1ZM",
        "98AAACS0000A1ZM",
        "24AAACS0000A1ZM\n",
    ],
)
def test_bad_format(gstin):
    assert not has_valid_format(gstin)


@pytest.mark.parametrize("state", ["01", "38", "97", "99"])
def test_edge_state_codes(state):
    assert has_valid_format(state + "AAACS0000A1ZM")
