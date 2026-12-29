"""Work out what parking costs."""

FREE_MINUTES = 30
CENTS_PER_HOUR = 150
MOST_CENTS_PER_DAY = 1200
MINUTES_PER_DAY = 24 * 60


def minutes(text: str) -> int:
    """Read a time such as ``1:30`` and return the minutes."""
    hours, _, rest = text.partition(":")
    if not (hours.isdecimal() and rest.isdecimal() and len(rest) == 2):
        raise ValueError(f"not a time: {text}")
    if int(rest) > 59:
        raise ValueError(f"not a time: {text}")
    return int(hours) * 60 + int(rest)


def fee(minutes: int) -> int:
    """Return the fee in cents."""
    if minutes < 0:
        raise ValueError("the minutes are negative")
    if minutes <= FREE_MINUTES:
        return 0
    days, rest = divmod(minutes, MINUTES_PER_DAY)
    begun_hours = -(-rest // 60)
    last_day = min(begun_hours * CENTS_PER_HOUR, MOST_CENTS_PER_DAY)
    return days * MOST_CENTS_PER_DAY + last_day
