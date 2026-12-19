"""Helioviewer access for time-matched SDO/AIA images."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment
from solar_wind.analysis.solar_wcs import AIAWCSMetadata, parse_helioviewer_jp2_header
from solar_wind.analysis.solar_geometry import (
    SolarDiskGeometry,
    solar_disk_geometry_from_helioviewer,
)

API_BASE = "https://api.helioviewer.org/v2"
AIA_304_SOURCE_ID = 13
IMAGE_WIDTH = 1024
MAX_IMAGE_WIDTH = 4096
MAX_IMAGE_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class HelioviewerAIAImage:
    """A rendered image and geometry belonging to the same JP2 frame."""

    image: bytes
    metadata: Mapping[str, object]
    geometry: SolarDiskGeometry
    observed_at: str
    image_id: int
    requested_width: int


def fetch_aia304_image(
    *,
    requested_at: datetime | None = None,
    image_width: int = IMAGE_WIDTH,
    client: httpx.Client | None = None,
) -> HelioviewerAIAImage:
    """Fetch a rendered AIA 304 frame by its exact Helioviewer image ID.

    The default 1024-pixel output preserves the lightweight UI path. Pass
    image_width=4096 to request the native AIA dimensions for WCS-based
    validation and analysis, avoiding any WCS resize in that path. The API
    does not upscale sources smaller than the requested width.
    """
    if isinstance(image_width, bool) or not isinstance(image_width, int) or not 1 <= image_width <= MAX_IMAGE_WIDTH:
        raise ValueError(f"image_width должен быть целым числом от 1 до {MAX_IMAGE_WIDTH}.")

    moment = requested_at or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        raise ValueError("requested_at должен содержать часовой пояс.")
    date_value = moment.astimezone(timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

    normalize_proxy_environment()
    owns_client = client is None
    session = client or httpx.Client(
        timeout=httpx.Timeout(45.0, connect=15.0),
        follow_redirects=True,
        headers={"User-Agent": "SolarWind/0.4"},
    )
    try:
        metadata_response = session.get(
            f"{API_BASE}/getClosestImage/",
            params={"date": date_value, "sourceId": AIA_304_SOURCE_ID},
        )
        metadata_response.raise_for_status()
        metadata = metadata_response.json()
        if not isinstance(metadata, dict):
            raise ValueError("Helioviewer вернул некорректные метаданные.")
        geometry = solar_disk_geometry_from_helioviewer(metadata)

        raw_id = metadata.get("id")
        if isinstance(raw_id, bool):
            raise ValueError("Helioviewer вернул некорректный ID кадра.")
        try:
            image_id = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("Helioviewer не указал ID кадра.") from exc
        if image_id <= 0:
            raise ValueError("Helioviewer вернул некорректный ID кадра.")

        image_response = session.get(
            f"{API_BASE}/downloadImage/",
            params={"id": image_id, "width": image_width, "type": "jpg"},
        )
        image_response.raise_for_status()
        content_type = image_response.headers.get("content-type", "").lower()
        image = image_response.content
        if not image or len(image) > MAX_IMAGE_BYTES:
            raise ValueError("Helioviewer вернул пустое или слишком большое изображение.")
        # The API documents a binary image response, but deployments/proxies
        # may label it application/octet-stream. Validate the requested JPEG
        # by its file signature instead of relying on the HTTP MIME label.
        if not image.startswith(b"\xff\xd8\xff"):
            raise ValueError(
                "Helioviewer вернул данные, не являющиеся JPEG-изображением "
                f"(Content-Type: {content_type or 'не указан'})."
            )

        observed_at = str(metadata.get("date") or "")
        if not observed_at:
            raise ValueError("Helioviewer не указал время выбранного кадра.")

        return HelioviewerAIAImage(
            image=image,
            metadata=dict(metadata),
            geometry=geometry,
            observed_at=observed_at,
            image_id=image_id,
            requested_width=image_width,
        )
    finally:
        if owns_client:
            session.close()



def fetch_aia304_wcs_metadata(
    image_id: int,
    *,
    client: httpx.Client | None = None,
) -> AIAWCSMetadata:
    """Fetch and parse the FITS/WCS XML header for one exact JP2 image ID.

    This is deliberately separate from image download: callers can inspect
    metadata completeness without changing the existing rendering path.
    """
    if isinstance(image_id, bool) or not isinstance(image_id, int) or image_id <= 0:
        raise ValueError("ID кадра Helioviewer должен быть положительным целым числом.")

    normalize_proxy_environment()
    owns_client = client is None
    session = client or httpx.Client(
        timeout=httpx.Timeout(45.0, connect=15.0),
        follow_redirects=True,
        headers={"User-Agent": "SolarWind/0.4"},
    )
    try:
        response = session.get(
            f"{API_BASE}/getJP2Header/",
            params={"id": image_id},
        )
        response.raise_for_status()
        return parse_helioviewer_jp2_header(response.text)
    finally:
        if owns_client:
            session.close()
