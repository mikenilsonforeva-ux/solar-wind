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
            content=b"\xff\xd8\xffjpeg-frame",
            headers={"content-type": "application/octet-stream"},
        )


def test_aia304_image_and_geometry_use_the_same_helioviewer_frame():
    client = FakeClient()
    result = fetch_aia304_image(
        requested_at=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
        client=client,
    )

    assert result.image == b"\xff\xd8\xffjpeg-frame"
    assert result.image_id == 987654
    assert result.requested_width == 1024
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
    assert result.image.startswith(b"\xff\xd8\xff")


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



def test_fetch_wcs_metadata_requests_header_for_exact_image_id():
    from solar_wind.data.providers.helioviewer import fetch_aia304_wcs_metadata

    class HeaderResponse:
        text = """<meta><fits>
          <CTYPE1>HPLN-TAN</CTYPE1><CTYPE2>HPLT-TAN</CTYPE2>
          <CRPIX1>2048.5</CRPIX1><CRPIX2>2048.5</CRPIX2>
          <CRVAL1>0</CRVAL1><CRVAL2>0</CRVAL2>
          <CDELT1>0.6</CDELT1><CDELT2>0.6</CDELT2>
          <DATE-OBS>2026-12-19T00:00:00</DATE-OBS>
          <DSUN_OBS>147100000000</DSUN_OBS><HGLT_OBS>5</HGLT_OBS>
          <CRLN_OBS>120</CRLN_OBS><CROTA2>0</CROTA2>
        </fits></meta>"""

        def raise_for_status(self):
            return None

    class HeaderClient:
        calls = []

        def get(self, url, *, params):
            self.calls.append((url, params))
            return HeaderResponse()

    client = HeaderClient()
    result = fetch_aia304_wcs_metadata(194986589, client=client)
    assert result.ready_for_heliographic_projection
    assert client.calls == [
        ("https://api.helioviewer.org/v2/getJP2Header/", {"id": 194986589})
    ]


def test_fetch_wcs_metadata_rejects_invalid_image_id():
    import pytest
    from solar_wind.data.providers.helioviewer import fetch_aia304_wcs_metadata

    with pytest.raises(ValueError, match="положительным целым"):
        fetch_aia304_wcs_metadata(0, client=FakeClient())



def test_aia304_provider_can_request_native_resolution():
    client = FakeClient()
    result = fetch_aia304_image(
        requested_at=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
        image_width=4096,
        client=client,
    )

    assert result.requested_width == 4096
    assert client.calls[1][1] == {
        "id": 987654,
        "width": 4096,
        "type": "jpg",
    }


def test_aia304_provider_rejects_invalid_requested_width():
    import pytest

    for width in (0, -1, 4097, True, 1024.0):
        with pytest.raises(ValueError, match="image_width"):
            fetch_aia304_image(image_width=width, client=FakeClient())



def test_aia304_provider_normalizes_nokoray_socks_proxy(monkeypatch):
    monkeypatch.setenv("ALL_PROXY", "socks://127.0.0.1:2080")
    fetch_aia304_image(
        requested_at=datetime(2026, 12, 19, 12, tzinfo=timezone.utc),
        client=FakeClient(),
    )
    import os

    assert os.environ["ALL_PROXY"] == "socks5://127.0.0.1:2080"
