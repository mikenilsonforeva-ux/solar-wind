"""Near-real-time SOHO/LASCO coronagraph browse images.

The NRL CGI endpoints publish the latest C2/C3 JPEG images. They are quick-look
products, not calibrated science images; observation time is reported only when
the HTTP response supplies a trustworthy Last-Modified header.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Mapping

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment

LASCO_IMAGE_URLS = {
    "C2": "https://lasco-www.nrl.navy.mil/cgi-bin/latest_img.cgi?c2+jpg24=",
    "C3": "https://lasco-www.nrl.navy.mil/cgi-bin/latest_img.cgi?c3+jpg24=",
}
MAX_IMAGE_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class LascoImage:
    instrument: str
    image: bytes
    http_modified_at: datetime | None
    retrieved_at: datetime
    source_url: str


def _http_modified_time(headers: Mapping[str, str]) -> datetime | None:
    raw = headers.get("Last-Modified") or headers.get("last-modified")
    if not raw:
        return None
    try:
        stamp = parsedate_to_datetime(raw)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def fetch_lasco_images(
    *,
    client: httpx.Client | None = None,
) -> dict[str, LascoImage]:
    """Fetch latest C2 and C3 JPEG browse images from the official NRL endpoints."""
    normalize_proxy_environment()
    owns_client = client is None
    session = client or httpx.Client(
        timeout=httpx.Timeout(25.0, connect=12.0),
        follow_redirects=True,
        headers={"User-Agent": "SolarWind/0.6"},
    )
    try:
        result = {}
        for instrument, url in LASCO_IMAGE_URLS.items():
            response = session.get(url)
            response.raise_for_status()
            image = response.content
            if not image or len(image) > MAX_IMAGE_BYTES:
                raise ValueError(f"SOHO/LASCO {instrument}: пустое или слишком большое изображение.")
            if not image.startswith(bytes((255, 216, 255))):
                raise ValueError(f"SOHO/LASCO {instrument}: сервер вернул не JPEG.")
            result[instrument] = LascoImage(
                instrument=instrument,
                image=image,
                http_modified_at=_http_modified_time(response.headers),
                retrieved_at=datetime.now(timezone.utc),
                source_url=url,
            )
        return result
    finally:
        if owns_client:
            session.close()
