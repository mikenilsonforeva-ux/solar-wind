import argparse
from datetime import datetime, timezone

import pytest

from tools.validate_aia304 import parse_timestamp


def test_validation_timestamp_accepts_utc_z_suffix():
    parsed = parse_timestamp("2026-12-19T00:15:00Z")
    assert parsed == datetime(2026, 12, 19, 0, 15, tzinfo=timezone.utc)


def test_validation_timestamp_normalizes_offset_to_utc():
    parsed = parse_timestamp("2026-12-19T03:15:00+03:00")
    assert parsed == datetime(2026, 12, 19, 0, 15, tzinfo=timezone.utc)


def test_validation_timestamp_rejects_missing_timezone():
    with pytest.raises(argparse.ArgumentTypeError, match="часовой пояс"):
        parse_timestamp("2026-12-19T00:15:00")
