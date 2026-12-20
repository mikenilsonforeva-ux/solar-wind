"""Solar disk geometry extracted from solar FITS metadata.

No image-based limb fitting is performed. Returned coordinates are zero-based
pixel coordinates, suitable for the AIA candidate detector.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class SolarDiskGeometry:
    center_x: float
    center_y: float
    radius: float
    source: str


def _number(header: Mapping[str, object], *keys: str) -> float | None:
    normalized = {str(key).upper(): value for key, value in header.items()}
    for key in keys:
        value = normalized.get(key)
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if isfinite(number):
            return number
    return None


def solar_disk_geometry_from_header(
    header: Mapping[str, object],
) -> SolarDiskGeometry:
    """Read disk center/radius from AIA or solar WCS FITS header keywords.

    Center precedence:
      1. AIA X0/Y0 (zero-based detector coordinates).
      2. FITS CRPIX1/2 converted from one-based coordinates, but only when
         CRVAL1/2 explicitly identify the solar disk center (both zero).

    Radius precedence:
      1. R_SUN, SOLAR_R, or RADIUS in pixels.
      2. RSUN_OBS in arcsec divided by the mean absolute CDELT1/2
         plate scale in arcsec/pixel.

    Missing or ambiguous metadata raises ValueError rather than guessing.
    """
    x0 = _number(header, "X0")
    y0 = _number(header, "Y0")
    if x0 is not None and y0 is not None:
        center_x, center_y = x0, y0
        center_source = "AIA X0/Y0"
    else:
        crpix1 = _number(header, "CRPIX1")
        crpix2 = _number(header, "CRPIX2")
        crval1 = _number(header, "CRVAL1")
        crval2 = _number(header, "CRVAL2")
        if (
            crpix1 is None or crpix2 is None
            or crval1 is None or crval2 is None
            or abs(crval1) > 1e-6 or abs(crval2) > 1e-6
        ):
            raise ValueError(
                "Не удалось определить центр диска: нужны X0/Y0 "
                "или CRPIX1/2 с CRVAL1/2 = 0."
            )
        center_x, center_y = crpix1 - 1.0, crpix2 - 1.0
        center_source = "FITS CRPIX1/2 (1-based)"

    radius = _number(header, "R_SUN", "SOLAR_R", "RADIUS")
    radius_source = "pixel radius keyword"
    if radius is None:
        apparent_radius = _number(header, "RSUN_OBS", "RSUN_ARC")
        scale_x = _number(header, "CDELT1")
        scale_y = _number(header, "CDELT2")
        if (
            apparent_radius is None or apparent_radius <= 0
            or scale_x is None or scale_y is None
            or scale_x == 0 or scale_y == 0
        ):
            raise ValueError(
                "Не удалось определить радиус диска: нужны R_SUN/SOLAR_R/"
                "RADIUS или RSUN_OBS вместе с CDELT1/2."
            )
        radius = apparent_radius / ((abs(scale_x) + abs(scale_y)) / 2.0)
        radius_source = "RSUN_OBS / mean(|CDELT1|, |CDELT2|)"

    if radius <= 0 or not all(isfinite(v) for v in (center_x, center_y, radius)):
        raise ValueError("Метаданные содержат некорректную геометрию диска.")

    return SolarDiskGeometry(
        center_x=center_x,
        center_y=center_y,
        radius=radius,
        source=f"{center_source}; {radius_source}",
    )


def solar_disk_geometry_from_helioviewer(
    metadata: Mapping[str, object],
) -> SolarDiskGeometry:
    """Convert Helioviewer getClosestImage metadata to detector coordinates.

    Helioviewer reports refPixelX/refPixelY in FITS-style one-based
    coordinates and rsun directly in source-image pixels. This adapter does
    not mix metadata from a different image or infer missing values.
    """
    ref_x = _number(metadata, "REFPIXELX")
    ref_y = _number(metadata, "REFPIXELY")
    radius = _number(metadata, "RSUN")
    width = _number(metadata, "WIDTH")
    height = _number(metadata, "HEIGHT")
    if any(value is None for value in (ref_x, ref_y, radius, width, height)):
        raise ValueError(
            "Метаданные Helioviewer должны содержать refPixelX, refPixelY, "
            "rsun, width и height."
        )

    center_x = ref_x - 1.0
    center_y = ref_y - 1.0
    if (
        radius <= 0 or width <= 0 or height <= 0
        or not (0 <= center_x < width and 0 <= center_y < height)
    ):
        raise ValueError("Метаданные Helioviewer содержат некорректную геометрию.")

    return SolarDiskGeometry(
        center_x=center_x,
        center_y=center_y,
        radius=radius,
        source="Helioviewer getClosestImage: refPixelX/Y, rsun",
    )

def scale_solar_disk_geometry(
    geometry: SolarDiskGeometry,
    *,
    source_width: int,
    source_height: int,
    target_width: int,
    target_height: int,
) -> SolarDiskGeometry:
    """Scale source-pixel disk geometry to a resized image without guessing."""
    if min(source_width, source_height, target_width, target_height) <= 0:
        raise ValueError("Размеры исходного и целевого изображения должны быть положительными.")
    scale_x = target_width / source_width
    scale_y = target_height / source_height
    if abs(scale_x - scale_y) > max(scale_x, scale_y) * 1e-3:
        raise ValueError("Изображение изменено с неодинаковым масштабом по осям.")
    scale = (scale_x + scale_y) / 2.0
    return SolarDiskGeometry(
        center_x=geometry.center_x * scale,
        center_y=geometry.center_y * scale,
        radius=geometry.radius * scale,
        source=f"{geometry.source}; resized ×{scale:.6g}",
    )
