from datetime import datetime, timezone

import pytest

from solar_wind.data.providers.hmi import (
    HMI_MAGNETOGRAM_URL,
    HMI_TIMESTAMPS_URL,
    _parse_timestamp,
    fetch_hmi_magnetogram,
)


class FakeResponse:
    def __init__(self, *, text="", content=b""):
        self.text = text
        self.content = content

    def raise_for_status(self):
        return None


class FakeClient:
    def __init__(self, image=b"GIF89a-frame", timestamps="continuum:\t20261219_120000\nmagnetogram:\t20261219_121038\ndopplergram:\t20261219_121038"):
        self.calls = []
        self.image = image
        self.timestamps = timestamps

    def get(self, url):
        self.calls.append(url)
        if url == HMI_TIMESTAMPS_URL:
            return FakeResponse(text=self.timestamps)
        return FakeResponse(content=self.image)


def test_parse_hmi_timestamp_as_utc():
    assert _parse_timestamp(
        "continuum:\t20261219_120000\nmagnetogram:\t20261219_121038\ndopplergram:\t20261219_121038"
    ) == datetime(
        2026, 12, 19, 12, 10, 38, tzinfo=timezone.utc
    )


def test_parse_hmi_timestamp_rejects_missing_or_invalid_value():
    with pytest.raises(ValueError, match="не указал время"):
        _parse_timestamp("continuum: 20261219_121038")
    with pytest.raises(ValueError, match="некорректное время"):
        _parse_timestamp("magnetogram: broken")


def test_fetch_hmi_magnetogram_uses_jsoc_image_and_timestamp():
    client = FakeClient()
    result = fetch_hmi_magnetogram(client=client)
    assert result.image == b"GIF89a-frame"
    assert result.observed_at == datetime(
        2026, 12, 19, 12, 10, 38, tzinfo=timezone.utc
    )
    assert result.source_url == HMI_MAGNETOGRAM_URL
    assert client.calls == [HMI_TIMESTAMPS_URL, HMI_MAGNETOGRAM_URL]


def test_fetch_hmi_magnetogram_rejects_non_gif():
    with pytest.raises(ValueError, match="не являющиеся GIF"):
        fetch_hmi_magnetogram(client=FakeClient(image=b"not an image"))
