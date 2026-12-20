"""Rescale FITS WCS metadata under an explicit resize-coordinate assumption.

The current mapping assumes zero-based output pixel coordinates map to source
coordinates by multiplication with source_size / target_size. Helioviewer's
public API documents the requested output width, but does not specify the
resampling pixel-origin convention. Therefore this mapping is provisional and
must not be treated as empirically calibrated for downloadImage(width<source).
No solar-coordinate transformation is performed here.
"""
from __future__ import annotations

from collections.abc import Mapping
from math import isfinite

_PC_KEYS = ("PC1_1", "PC1_2", "PC2_1", "PC2_2")
_CD_KEYS = ("CD1_1", "CD1_2", "CD2_1", "CD2_2")


def rescale_fits_wcs_header(
    header: Mapping[str, object],
    *,
    source_width: int,
    source_height: int,
    target_width: int,
    target_height: int,
) -> dict[str, object]:
    """Return a copied FITS header whose WCS matches a resized image.

    FITS CRPIX is one-based. For a zero-based output pixel x, the source
    coordinate is x * (source_width / target_width), matching the established
    Helioviewer refPixel scaling convention. Therefore:
      CRPIX_out = (CRPIX_source - 1) / scale + 1
      CDELT_out = CDELT_source * scale
    CD matrix elements are scaled instead of CDELT when a CD matrix is used.
    """
    sizes = (source_width, source_height, target_width, target_height)
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
           for value in sizes):
        raise ValueError("Размеры исходного и целевого изображения должны быть положительными.")
    scale_x = source_width / target_width
    scale_y = source_height / target_height
    if abs(scale_x - scale_y) > max(scale_x, scale_y) * 1e-9:
        raise ValueError("WCS можно масштабировать только при одинаковом масштабе по осям.")

    result = dict(header)
    for key in ("CRPIX1", "CRPIX2"):
        try:
            value = float(header[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Для масштабирования WCS требуется числовое поле {key}.") from exc
        if not isfinite(value):
            raise ValueError(f"Поле {key} должно быть конечным числом.")
        result[key] = (value - 1.0) / scale_x + 1.0

    has_cd = all(key in header for key in _CD_KEYS)
    has_pc = all(key in header for key in _PC_KEYS)
    if any(key in header for key in _CD_KEYS) and not has_cd:
        raise ValueError("Матрица CD должна содержать все четыре элемента.")
    if any(key in header for key in _PC_KEYS) and not has_pc:
        raise ValueError("Матрица PC должна содержать все четыре элемента.")

    if has_cd:
        for key in _CD_KEYS:
            value = float(header[key])
            if not isfinite(value):
                raise ValueError(f"Поле {key} должно быть конечным числом.")
            result[key] = value * scale_x
    else:
        for key in ("CDELT1", "CDELT2"):
            try:
                value = float(header[key])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Для масштабирования WCS требуется числовое поле {key}.") from exc
            if not isfinite(value):
                raise ValueError(f"Поле {key} должно быть конечным числом.")
            result[key] = value * scale_x

    result["NAXIS1"] = target_width
    result["NAXIS2"] = target_height
    return result
