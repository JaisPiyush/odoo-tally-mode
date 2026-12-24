"""IMEI helpers (pure functions, no ORM)."""
import re

_NON_DIGITS = re.compile(r'\D')


def normalize_imei(value):
    """Strip spaces, dashes and slashes that scanners and packing lists add."""
    if not value:
        return value
    return _NON_DIGITS.sub('', value)


def luhn_ok(digits):
    """True if the digit string passes the Luhn check (used for IMEI check digits)."""
    if not digits or not digits.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def imei_problem(value):
    """Return None if value is a valid IMEI, else a short reason."""
    digits = normalize_imei(value)
    if not digits or len(digits) != 15:
        return 'must be 15 digits'
    if not luhn_ok(digits):
        return 'fails the check digit (Luhn)'
    return None
