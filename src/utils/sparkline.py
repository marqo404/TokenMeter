"""ASCII unicode sparkline for daily spend trends."""

from __future__ import annotations

from typing import Sequence

# 8-step block ladder used by every console reporter
_BARS = "▁▂▃▄▅▆▇█"


def sparkline(values: Sequence[float]) -> str:
    """Render a sequence of floats as a unicode sparkline.

    Empty sequence returns an empty string. Constant sequence renders
    as the lowest bar repeated. Negative values are clamped to zero.
    """

    if not values:
        return ""
    cleaned = [max(float(v), 0.0) for v in values]
    lo = min(cleaned)
    hi = max(cleaned)
    span = hi - lo
    if span <= 1e-9:
        return _BARS[0] * len(cleaned)
    out_chars = []
    steps = len(_BARS) - 1
    for v in cleaned:
        idx = int(round((v - lo) / span * steps))
        idx = max(0, min(steps, idx))
        out_chars.append(_BARS[idx])
    return "".join(out_chars)


def labelled_sparkline(label: str, values: Sequence[float], width: int = 16) -> str:
    """Combine a label with a fixed-width sparkline for table layouts."""

    bars = sparkline(values)
    if len(bars) > width:
        bars = bars[-width:]
    return f"{label:<10} {bars}"
