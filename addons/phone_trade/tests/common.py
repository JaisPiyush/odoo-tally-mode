def make_imei(body14):
    """Append the Luhn check digit to a 14-digit body."""
    digits = [int(c) for c in body14]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return body14 + str((10 - total % 10) % 10)
