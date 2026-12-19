from datetime import datetime, timedelta, timezone

import pytest

from solar_wind.data import image_archive


def test_save_and_load_latest_image_per_channel(tmp_path, monkeypatch):
    monkeypatch.setattr(image_archive, "_archive_dir", lambda: tmp_path)
    first = bytes((255, 216, 255)) + b"first"
    second = bytes((255, 216, 255)) + b"second"
    image_archive.save_image("0171", first, "Sat, 19 Dec 2026 10:00:00 GMT")
    image_archive.save_image("0193", second, "Sat, 19 Dec 2026 10:01:00 GMT")
    cached = image_archive.load_latest_image("0171")
    assert cached["data"] == first
    assert cached["modified"] == "Sat, 19 Dec 2026 10:00:00 GMT"
    assert image_archive.load_latest_image("0193")["data"] == second
    assert image_archive.load_latest_image("0211") is None


def test_archive_keeps_only_five_images_per_channel(tmp_path, monkeypatch):
    monkeypatch.setattr(image_archive, "_archive_dir", lambda: tmp_path)
    # Deterministic creation order even on filesystems with coarse timestamp resolution.
    base = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
    ticks = iter(base + timedelta(seconds=index) for index in range(7))

    class Clock:
        @staticmethod
        def now(tz=None):
            value = next(ticks)
            return value.astimezone(tz) if tz else value

    monkeypatch.setattr(image_archive, "datetime", Clock)
    for index in range(7):
        image_archive.save_image("0304", bytes((255, 216, 255)) + bytes((index,)))
    assert len(list(tmp_path.glob("aia_0304_*.jpg"))) == 5
    assert image_archive.load_latest_image("0304")["data"] == bytes((255, 216, 255, 6))

    assert len(list(tmp_path.glob("aia_0304_*.jpg"))) == 5
    assert image_archive.load_latest_image("0304")["data"] == bytes((255, 216, 255, 6))


@pytest.mark.parametrize("channel", ["bad", "", "304"])
def test_rejects_unknown_channel(tmp_path, monkeypatch, channel):
    monkeypatch.setattr(image_archive, "_archive_dir", lambda: tmp_path)
    with pytest.raises(ValueError, match="Неизвестный канал"):
        image_archive.load_latest_image(channel)


def test_rejects_non_jpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(image_archive, "_archive_dir", lambda: tmp_path)
    with pytest.raises(ValueError, match="JPEG"):
        image_archive.save_image("0171", b"not an image")


def test_list_images_returns_frames_newest_first(tmp_path, monkeypatch):
    monkeypatch.setattr(image_archive, "_archive_dir", lambda: tmp_path)
    # Use controlled timestamps: filesystem/runner clock resolution must not
    # decide the ordering of frames created in a tight test loop.
    base = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
    ticks = iter(base + timedelta(seconds=index) for index in range(3))

    class Clock:
        @staticmethod
        def now(tz=None):
            value = next(ticks)
            return value.astimezone(tz) if tz else value

    monkeypatch.setattr(image_archive, "datetime", Clock)
    payloads = [bytes((255, 216, 255, index)) for index in range(3)]
    for payload in payloads:
        image_archive.save_image("0171", payload)
    frames = image_archive.list_images("0171")
    assert [frame["data"] for frame in frames] == list(reversed(payloads))
    assert len(frames) == 3


def test_list_images_returns_empty_for_valid_empty_channel(tmp_path, monkeypatch):
    monkeypatch.setattr(image_archive, "_archive_dir", lambda: tmp_path)
    assert image_archive.list_images("0211") == []


def test_list_images_rejects_unknown_channel(tmp_path, monkeypatch):
    monkeypatch.setattr(image_archive, "_archive_dir", lambda: tmp_path)
    with pytest.raises(ValueError, match="Неизвестный канал"):
        image_archive.list_images("304")
