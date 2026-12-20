from datetime import UTC, datetime, timedelta

import pytest

from solar_wind.analysis.freshness import age_seconds, format_age, is_stale

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def test_age_seconds_accepts_utc_z_timestamp():
    stamp = (NOW - timedelta(minutes=7)).isoformat().replace("+00:00", "Z")
    assert age_seconds(stamp, now=NOW) == 420


def test_age_seconds_normalizes_timezone_offsets():
    assert age_seconds("2026-12-19T14:00:00+02:00", now=NOW) == 0


@pytest.mark.parametrize("stamp", [None, "", "not-a-date", "2026-12-19T11:00:00"])
def test_age_seconds_returns_unknown_for_invalid_or_naive_timestamp(stamp):
    assert age_seconds(stamp, now=NOW) is None


def test_future_timestamp_is_unknown_instead_of_fresh():
    future = (NOW + timedelta(seconds=1)).isoformat()
    assert age_seconds(future, now=NOW) is None


def test_is_stale_distinguishes_fresh_stale_and_unknown():
    fresh = (NOW - timedelta(minutes=4)).isoformat()
    stale = (NOW - timedelta(minutes=21)).isoformat()
    assert is_stale(fresh, stale_after_seconds=900, now=NOW) is False
    assert is_stale(stale, stale_after_seconds=900, now=NOW) is True
    assert is_stale("bad", stale_after_seconds=900, now=NOW) is None


def test_is_stale_rejects_negative_threshold():
    with pytest.raises(ValueError, match="отрицательным"):
        is_stale(NOW.isoformat(), stale_after_seconds=-1, now=NOW)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [(0, "менее минуты"), (3599, "59 мин"), (3600, "1 ч"), (3660, "1 ч 1 мин"),
     (86400, "1 дн"), (90000, "1 дн 1 ч"), (None, "возраст неизвестен")],
)
def test_format_age(seconds, expected):
    assert format_age(seconds) == expected


def test_age_seconds_assume_utc_accepts_naive_noaa_timestamps():
    assert age_seconds("2026-12-19 11:55:00", now=NOW, assume_utc=True) == 300
    assert age_seconds("2026-12-19 11:55:00.000", now=NOW, assume_utc=True) == 300
    assert age_seconds("not-a-date", now=NOW, assume_utc=True) is None


def test_describe_age_fresh_stale_and_unknown():
    from solar_wind.analysis.freshness import describe_age

    assert describe_age("2026-12-19 11:55:00", 900, now=NOW, assume_utc=True) == "5 мин"
    assert describe_age("2026-12-19 11:00:00", 900, now=NOW, assume_utc=True) == "УСТАРЕЛО · 1 ч"
    assert describe_age("2026-12-19 11:55:00", 900, now=NOW) == "возраст неизвестен"
    assert describe_age(None, 900, now=NOW) == "возраст неизвестен"


def test_format_utc_is_readable_and_tolerant():
    from solar_wind.analysis.freshness import format_utc

    assert format_utc("2026-12-19T10:01:08.840237+00:00") == "2026-12-19 10:01 UTC"
    assert format_utc("2026-12-19 10:01:00") == "2026-12-19 10:01 UTC"
    assert format_utc("2026-12-19T12:01:00+02:00") == "2026-12-19 10:01 UTC"
    assert format_utc(None) == "—"
    assert format_utc("мусор") == "мусор"
