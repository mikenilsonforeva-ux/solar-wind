from datetime import datetime, timezone

from solar_wind.data.providers.helioviewer import fetch_aia304_image


class FakeResponse:
    def __init__(self, *, payload=None, content=b"", headers=None):
        self.payload = payload
        self.content = content
        self.headers = headers or {}

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeClient:
    def __init__(self):
        self.calls = []

    def get(self, url, *, params):
        self.calls.append((url, params))
        if url.endswith("/getClosestImage/"):
            return FakeResponse(payload={
                "id": 987654,
                "date": "2026-12-19 11:59:48",
                "width": 4096,
                "height": 4096,
                "refPixelX": 2048.5,
                "refPixelY": 2048.5,
                "rsun": 1580.0,
            })
        return FakeResponse(
            content=b"\\xff\\xd8\\xffjpeg-frame",
            headers={"content-type": "application/octet-stream"},
        )


def test_aia304_image_and_geometry_use_the_same_helioviewer_frame():
    client = FakeClient()
    result = fetch_aia304_image(
        requested_at=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
        client=client,
    )

    assert result.image == b"\\xff\\xd8\\xffjpeg-frame"
    assert result.image_id == 987654
    assert result.observed_at == "2026-12-19 11:59:48"
    assert result.geometry.center_x == 2047.5
    assert result.geometry.center_y == 2047.5
    assert result.geometry.radius == 1580.0
    assert client.calls[0][1] == {
        "date": "2026-12-19T12:00:00Z",
        "sourceId": 13,
    }
    assert client.calls[1][1] == {
        "id": 987654,
        "width": 1024,
        "type": "jpg",
    }


def test_aia304_provider_rejects_naive_requested_datetime():
    try:
        fetch_aia304_image(
            requested_at=datetime(2026, 12, 19, 12),
            client=FakeClient(),
        )
    except ValueError as exc:
        assert "часовой пояс" in str(exc)
    else:
        raise AssertionError("Ожидалась ошибка часового пояса")

 
def test_aia304_provider_validates_jpeg_signature_not_mime_type():
    client = FakeClient()
    result = fetch_aia304_image(
        requested_at=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
        client=client,
    )
    assert result.image.startswith(b"\\xff\\xd8\\xff")


def test_aia304_provider_rejects_non_jpeg_payload():
    client = FakeClient()
    original_get = client.get

    def get_invalid(url, *, params):
        response = original_get(url, params=params)
        if url.endswith("/downloadImage/"):
            return FakeResponse(
                content=b"not-an-image",
                headers={"content-type": "application/octet-stream"},
            )
        return response

    client.get = get_invalid
    try:
        fetch_aia304_image(
            requested_at=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
            client=client,
        )
    except ValueError as exc:
        assert "не являющиеся JPEG" in str(exc)
    else:
        raise AssertionError("Ожидалась ошибка для не-JPEG данных")
