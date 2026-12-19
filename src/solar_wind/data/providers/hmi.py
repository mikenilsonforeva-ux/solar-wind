"""Near-real-time SDO/HMI line-of-sight magnetogram browse images."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping

import httpx

from solar_wind.data.providers.network import normalize_proxy_environment

HMI_LATEST_BASE = "https://jsoc1.stanford.edu/data/hmi/images/latest"
HMI_MAGNETOGRAM_URL = f"{HMI_LATEST_BASE}/HMI_latest_Mag_1024x1024.gif"
HMI_TIMESTAMPS_URL = f"{HMI_LATEST_BASE}/image_times_UTC"
MAX_IMAGE_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class HMIMagnetogram:
    """Rendered NRT line-of-sight magnetogram and its observation timestamp."""

    image: bytes
    observed_at: datetime
    retrieved_at: datetime
    source_url: str


def _parse_timestamp(payload: str) -> datetime:
    # JSOC publishes one key/value pair per line, separated by a tab:
    # "magnetogram:\t20261219_163438". Do not tokenize on whitespace,
    # because that separates the key from its value.
    for line in payload.splitlines():
        key, separator, raw_value = line.partition(":")
        if separator and key.strip().lower() == "magnetogram":
            value = raw_value.strip().split()[0] if raw_value.strip() else ""
            try:
                return datetime.strptime(value, "%Y%m%d_%H%M%S").replace(
                    tzinfo=timezone.utc
                )
            except ValueError as exc:
                raise ValueError("JSOC вернул некорректное время магнитограммы.") from exc
    raise ValueError("JSOC не указал время последней магнитограммы.")


def fetch_hmi_magnetogram(
    *,
    client: httpx.Client | None = None,
) -> HMIMagnetogram:
    """Fetch the current JSOC NRT GIF and the timestamp published for magnetograms.

    This is a display/browse product, not a calibrated FITS data product. The
    timestamp is read from JSOC's accompanying UTC timestamp file.
    """
    normalize_proxy_environment()
    owns_client = client is None
    session = client or httpx.Client(
        timeout=httpx.Timeout(30.0, connect=12.0),
        follow_redirects=True,
        headers={"User-Agent": "SolarWind/0.5"},
    )
    try:
        stamp_response = session.get(HMI_TIMESTAMPS_URL)
        stamp_response.raise_for_status()
        observed_at = _parse_timestamp(stamp_response.text)

        image_response = session.get(HMI_MAGNETOGRAM_URL)
        image_response.raise_for_status()
        image = image_response.content
        if not image or len(image) > MAX_IMAGE_BYTES:
            raise ValueError("JSOC вернул пустое или слишком большое изображение HMI.")
        if not image.startswith((b"GIF87a", b"GIF89a")):
            raise ValueError("JSOC вернул данные, не являющиеся GIF-магнитограммой HMI.")
        return HMIMagnetogram(
            image=image,
            observed_at=observed_at,
            retrieved_at=datetime.now(timezone.utc),
            source_url=HMI_MAGNETOGRAM_URL,
        )
    finally:
        if owns_client:
            session.close()
