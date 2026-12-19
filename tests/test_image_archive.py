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
    for index in range(7):
        image_archive.save_image("0304", bytes((255, 216, 255)) + bytes((index,)))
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
