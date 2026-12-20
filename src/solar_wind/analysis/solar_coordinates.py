"""Solar pixel-coordinate transforms backed by Astropy WCS and SunPy.

This module deliberately supports photospheric/on-disk coordinates only.
Off-limb AIA 304 candidates are elevated structures and cannot be assigned a
unique heliographic surface coordinate without an independently measured
height model.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class SolarSurfaceCoordinate:
    """A detector pixel mapped to solar surface coordinates."""

    pixel_x: float
    pixel_y: float
    hpc_tx_arcsec: float
    hpc_ty_arcsec: float
    stonyhurst_lon_deg: float
    stonyhurst_lat_deg: float
    carrington_lon_deg: float
    carrington_lat_deg: float


def _dependencies():
    try:
        import astropy.units as u
        import sunpy.coordinates  # noqa: F401  # Register SunPy frames with Astropy WCS.
        from astropy.io import fits
        from astropy.time import Time
        from astropy.wcs import WCS
        from sunpy.coordinates import HeliographicCarrington, HeliographicStonyhurst
    except ImportError as exc:
        raise RuntimeError(
            "Для солнечной проекции установите optional dependencies: "
            "python -m pip install -e '.[astronomy]'"
        ) from exc
    return u, fits, Time, WCS, HeliographicCarrington, HeliographicStonyhurst


def pixel_to_heliographic_surface(
    pixel_x: float,
    pixel_y: float,
    header: Mapping[str, object],
    *,
    source_width: int,
    source_height: int,
    image_width: int,
    image_height: int,
) -> SolarSurfaceCoordinate:
    """Transform a zero-based pixel in a resized AIA image to HGS and HGC.

    WCS reference pixels and scale are first resampled to the rendered image
    dimensions. The observer is constructed in the Carrington frame from
    CRLN_OBS, CRLT_OBS, and DSUN_OBS, avoiding an unsupported assumption that
    CRLN_OBS is a Stonyhurst longitude.

    Pixels outside the apparent solar disk are rejected: make_3d() assumes
    the photospheric surface and is not suitable for prominences.
    """
    if not all(isfinite(v) for v in (pixel_x, pixel_y)):
        raise ValueError("Координаты пикселя должны быть конечными числами.")

    from solar_wind.analysis.solar_wcs_resampling import rescale_fits_wcs_header

    u, fits, Time, WCS, HGC, HGS = _dependencies()
    scaled = rescale_fits_wcs_header(
        header,
        source_width=source_width,
        source_height=source_height,
        target_width=image_width,
        target_height=image_height,
    )

    required = ("CTYPE1", "CTYPE2", "CUNIT1", "CUNIT2", "DATE-OBS",
                "DSUN_OBS", "RSUN_REF", "CRLN_OBS", "CRLT_OBS")
    missing = [key for key in required if key not in scaled]
    if missing:
        raise ValueError("Для проекции отсутствуют FITS-поля: " + ", ".join(missing))
    if str(scaled["CTYPE1"]).upper() != "HPLN-TAN" or str(scaled["CTYPE2"]).upper() != "HPLT-TAN":
        raise ValueError("Поддерживается только WCS HPLN-TAN / HPLT-TAN.")
    if str(scaled["CUNIT1"]).lower() != "arcsec" or str(scaled["CUNIT2"]).lower() != "arcsec":
        raise ValueError("Для AIA HPLN/HPLT ожидаются единицы arcsec.")

    # Pass only actual WCS cards to Astropy. AIA's operational metadata
    # (DSUN_OBS, CRLN_OBS, etc.) is consumed separately below; including it in
    # the WCS header causes Astropy to emit misleading FITSFixedWarnings.
    wcs_prefixes = (
        "CTYPE", "CUNIT", "CRPIX", "CRVAL", "CDELT", "CROTA",
        "PC", "CD", "PV", "PS",
    )
    wcs_exact = {"WCSAXES", "LONPOLE", "LATPOLE", "RADESYS", "EQUINOX"}
    fits_header = fits.Header()
    for key, value in scaled.items():
        normalized = str(key).upper()
        if normalized not in wcs_exact and not normalized.startswith(wcs_prefixes):
            continue
        try:
            fits_header[normalized] = value
        except (ValueError, TypeError):
            continue

    try:
        wcs = WCS(fits_header, naxis=2)
        hpc = wcs.pixel_to_world(float(pixel_x), float(pixel_y))
    except Exception as exc:
        raise ValueError(f"Не удалось вычислить helioprojective WCS: {exc}") from exc

    if not hasattr(hpc, "make_3d"):
        raise ValueError("WCS не преобразован в координатную систему Helioprojective.")

    # RSUN_REF is the solar radius used by the source FITS data. SunPy's
    # default photospheric radius is different, so carry the header value
    # through every frame involved in the 2D-to-3D surface intersection.
    obstime = Time(str(scaled["DATE-OBS"]))
    rsun = float(scaled["RSUN_REF"]) * u.m
    if not isfinite(float(scaled["RSUN_REF"])) or float(scaled["RSUN_REF"]) <= 0:
        raise ValueError("RSUN_REF должен быть положительным конечным числом.")

    # CRLN_OBS/CRLT_OBS/DSUN_OBS describe the observer in apparent
    # Carrington coordinates. Helioprojective.observer, however, must be a
    # HeliographicStonyhurst coordinate (not an HGC frame). Build the
    # observer's self-referenced HGC coordinate, then explicitly transform
    # that location to HGS before attaching it to the HPC frame.
    observer_hgc = HGC(
        float(scaled["CRLN_OBS"]) * u.deg,
        float(scaled["CRLT_OBS"]) * u.deg,
        float(scaled["DSUN_OBS"]) * u.m,
        obstime=obstime,
        observer="self",
        rsun=rsun,
    )
    observer = observer_hgc.transform_to(HGS(obstime=obstime, rsun=rsun))
    hpc = hpc.replicate(observer=observer, obstime=obstime, rsun=rsun)
    surface = hpc.make_3d()
    if not isfinite(float(surface.distance.to_value(u.m))):
        raise ValueError("Пиксель находится вне солнечного диска; высота структуры неизвестна.")

    hgs = surface.transform_to(HGS(obstime=obstime, rsun=rsun))
    hgc = surface.transform_to(
        HGC(obstime=obstime, observer=observer, rsun=rsun)
    )
    return SolarSurfaceCoordinate(
        pixel_x=float(pixel_x),
        pixel_y=float(pixel_y),
        hpc_tx_arcsec=float(hpc.Tx.to_value(u.arcsec)),
        hpc_ty_arcsec=float(hpc.Ty.to_value(u.arcsec)),
        stonyhurst_lon_deg=float(hgs.lon.to_value(u.deg)),
        stonyhurst_lat_deg=float(hgs.lat.to_value(u.deg)),
        carrington_lon_deg=float(hgc.lon.to_value(u.deg)) % 360.0,
        carrington_lat_deg=float(hgc.lat.to_value(u.deg)),
    )
