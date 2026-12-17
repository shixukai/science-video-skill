"""Shared, finite positive frame rates for ffprobe consumers."""
import math


def parse_rate(value):
    """Return frames per second or None for absent, malformed or unusable rates."""
    if isinstance(value, bool):
        return None
    try:
        if isinstance(value, str) and "/" in value:
            numerator, denominator = value.split("/", 1)
            rate = float(numerator) / float(denominator)
        else:
            rate = float(value)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    return rate if math.isfinite(rate) and rate > 0 else None
