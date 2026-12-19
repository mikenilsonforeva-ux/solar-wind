from datetime import datetime, timezone

import pytest

from solar_wind.data.providers.lasco import (
    LASCO_IMAGE_URLS,
    _http_modified_time,
    fetch_lasco_images,
)


class FakeResponse:
    def __init__(self, content=bytes((255, 216, 255)) + b"image", headers=None):
        self.content = content
        self.headers = headers or {}

    def raise_for_status(self):
        return None


class FakeClient:
    def __init__(self, response=None):
        self.calls = []
        self.response = response or FakeResponse(
            headers={"Last-Modified": "Sat, 19 Dec 2026 12:34:56 GMT"}
        )

    def get(self, url):
        self.calls.append(url)
        return self.response


def test_lasco_http_modified_time_is_parsed_as_utc():
    assert _http_modified_time({"Last-Modified": "Sat, 19 Dec 2026 12:34:56 GMT"}) == (
        datetime(2026, 12, 19, 12, 34, 56, tzinfo=timezone.utc)
    )


def test_lasco_missing_or_invalid_http_modified_time_is_unknown():
    assert _http_modified_time({}) is None
    assert _http_modified_time({"Last-Modified": "not a date"}) is None


def test_fetch_lasco_images_uses_official_c2_and_c3_jpeg_endpoints():
    client = FakeClient()
    images = fetch_lasco_images(client=client)
    assert set(images) == {"C2", "C3"}
    assert images["C2"].image.startswith(bytes((255, 216, 255)))
    assert images["C2"].http_modified_at == datetime(
        2026, 12, 19, 12, 34, 56, tzinfo=timezone.utc
    )
    assert client.calls == list(LASCO_IMAGE_URLS.values())


def test_fetch_lasco_images_rejects_non_jpeg():
    with pytest.raises(ValueError, match="не JPEG"):
        fetch_lasco_images(client=FakeClient(FakeResponse(content=b"<html>error</html>")))
