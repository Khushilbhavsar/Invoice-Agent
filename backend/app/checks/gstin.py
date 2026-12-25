"""GSTIN format, state codes and check digit."""

import re

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PATTERN = re.compile(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]")

STATES = {
    "01": "Jammu and Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "25": "Daman and Diu",
    "26": "Dadra and Nagar Haveli and Daman and Diu",
    "27": "Maharashtra",
    "28": "Andhra Pradesh (old code)",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman and Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
    "99": "Centre Jurisdiction",
}


# Other ways these names are printed on invoices.
_ALIASES = {
    "orissa": "21",
    "pondicherry": "34",
    "uttaranchal": "05",
    "chattisgarh": "22",
    "tamilnadu": "33",
}
_NAMES = {name.lower(): code for code, name in STATES.items() if code not in ("25", "28")}


def find_state_code(text: str | None) -> str | None:
    """Read a state printed as "Gujarat (24)", "24-Gujarat" or just "Gujarat"."""
    if not text:
        return None
    for number in re.findall(r"(?<!\d)\d{1,2}(?!\d)", text):
        if number.zfill(2) in STATES:
            return number.zfill(2)
    wanted = re.sub(r"\s+", " ", text.lower().replace("&", "and"))
    names = _NAMES | _ALIASES
    # Longest first, so a short name inside a longer one is not picked by mistake.
    return next(
        (names[name] for name in sorted(names, key=len, reverse=True) if name in wanted), None
    )


def has_valid_format(gstin: str) -> bool:
    return PATTERN.fullmatch(gstin) is not None and gstin[:2] in STATES


def check_digit(first_14: str) -> str:
    """Work out the last character of a GSTIN from the 14 before it."""
    total = 0
    for position, character in enumerate(first_14):
        product = ALPHABET.index(character) * (1 if position % 2 == 0 else 2)
        total += product // 36 + product % 36
    return ALPHABET[(36 - total % 36) % 36]


def has_valid_check_digit(gstin: str) -> bool:
    return check_digit(gstin[:14]) == gstin[14]


def state_name(code: str) -> str:
    return STATES.get(code, f"state code {code}")
