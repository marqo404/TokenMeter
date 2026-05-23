"""Tests for src.utils — money, sparkline, timeparse."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.utils.money import (
    delta_pct,
    diff_usd,
    format_usd,
    percent,
    short_money,
    sum_usd,
)
from src.utils.sparkline import labelled_sparkline, sparkline
from src.utils.timeparse import (
    daily_buckets,
    humanize,
    now_utc,
    parse_window,
)


# -- timeparse --------------------------------------------------------------


def test_parse_window_relative_7d_returns_seven_day_span():
    ref = datetime(2025, 5, 20, 12, 0, 0, tzinfo=timezone.utc)
    start, end = parse_window("7d", ref=ref)
    assert end == ref
    assert (end - start) == timedelta(days=7)


def test_parse_window_24h_one_day_span():
    ref = datetime(2025, 5, 20, 12, 0, 0, tzinfo=timezone.utc)
    start, end = parse_window("24h", ref=ref)
    assert (end - start) == timedelta(hours=24)


def test_parse_window_today_starts_at_midnight():
    ref = datetime(2025, 5, 20, 9, 30, tzinfo=timezone.utc)
    start, end = parse_window("today", ref=ref)
    assert start.hour == 0 and start.minute == 0
    assert end == ref


def test_parse_window_yesterday_full_day():
    ref = datetime(2025, 5, 20, 9, 30, tzinfo=timezone.utc)
    start, end = parse_window("yesterday", ref=ref)
    assert (end - start) == timedelta(days=1)
    assert start.day == 19


def test_parse_window_invalid_raises():
    with pytest.raises(ValueError):
        parse_window("not-a-window")


def test_parse_window_empty_raises():
    with pytest.raises(ValueError):
        parse_window("")


def test_now_utc_returns_aware():
    n = now_utc()
    assert n.tzinfo is not None


def test_humanize_rounds_units():
    s = datetime(2025, 5, 1, tzinfo=timezone.utc)
    e = s + timedelta(days=2)
    assert humanize((s, e)).endswith("d")


def test_daily_buckets_at_least_one():
    s = datetime(2025, 5, 1, tzinfo=timezone.utc)
    assert daily_buckets((s, s)) >= 1


# -- sparkline --------------------------------------------------------------


def test_sparkline_renders_unicode_blocks():
    s = sparkline([1, 2, 3, 4, 5])
    assert isinstance(s, str)
    assert len(s) == 5
    # at least one block char
    assert any(ch in "▁▂▃▄▅▆▇█" for ch in s)


def test_sparkline_empty_returns_empty_string():
    assert sparkline([]) == ""


def test_sparkline_constant_returns_lowest_block():
    s = sparkline([3, 3, 3])
    assert s == "▁▁▁"


def test_labelled_sparkline_truncates_to_width():
    out = labelled_sparkline("mimo", [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], width=4)
    assert "mimo" in out
    bars_part = out.split()[-1]
    assert len(bars_part) <= 4


# -- money ------------------------------------------------------------------


def test_format_usd_includes_dollar_and_thousands():
    assert "$" in format_usd(1234.5)
    assert "1,234.50" in format_usd(1234.5)


def test_format_usd_negative_prefix():
    assert format_usd(-10.0).startswith("-$")


def test_sum_usd_handles_none():
    assert sum_usd([1.0, None, 2.5]) == 3.5


def test_diff_usd_basic():
    assert diff_usd(10.0, 4.0) == 6.0


def test_percent_returns_percentage_value():
    assert percent(50, 100) == 50.0


def test_percent_zero_denominator_returns_zero():
    assert percent(50, 0) == 0.0


def test_delta_pct_baseline_zero_returns_zero():
    assert delta_pct(50, 0) == 0.0


def test_short_money_formats_thousands_and_millions():
    assert short_money(1500).endswith("K")
    assert short_money(2_500_000).endswith("M")
    assert short_money(50).startswith("$")
