from datetime import datetime, timedelta, timezone

import pytest

from tools.aia304_hourly_sequence import hourly_schedule


def test_hourly_schedule_has_25_inclusive_utc_observations():
    start = datetime(2026, 12, 18, tzinfo=timezone(timedelta(hours=3)))
    schedule = hourly_schedule(start)
    assert len(schedule) == 25
    assert schedule[0] == datetime(2026, 12, 17, 21, tzinfo=timezone.utc)
    assert schedule[-1] == schedule[0] + timedelta(hours=24)
    assert all(item.tzinfo == timezone.utc for item in schedule)


def test_hourly_schedule_rejects_naive_start():
    with pytest.raises(ValueError, match="timezone-aware"):
        hourly_schedule(datetime(2026, 12, 18))


@pytest.mark.parametrize("hours", [0, -1, True])
def test_hourly_schedule_rejects_invalid_duration(hours):
    with pytest.raises(ValueError, match="positive integer"):
        hourly_schedule(datetime(2026, 12, 18, tzinfo=timezone.utc), hours)
