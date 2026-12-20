"""Strict parsing of WCS and observer metadata embedded in Helioviewer JP2 headers.

This module extracts metadata only. It does not perform coordinate transforms.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from xml.etree import ElementTree

_WCS_REQUIRED = (
    "CTYPE1", "CTYPE2", "CRPIX1", "CRPIX2",
    "CRVAL1", "CRVAL2", "CDELT1", "CDELT2",
)
_OBSERVER_REQUIRED = ("DATE-OBS", "DSUN_OBS", "CRLN_OBS")
_OBSERVER_LATITUDE_ALIASES = ("HGLT_OBS", "CRLT_OBS")
_ORIENTATION_KEYS = (
    "CROTA2", "PC1_1", "PC1_2", "PC2_1", "PC2_2",
    "CD1_1", "CD1_2", "CD2_1", "CD2_2",
)


@dataclass(frozen=True, slots=True)
class AIAWCSMetadata:
    """FITS header values plus explicit readiness diagnostics."""

    fits_header: Mapping[str, str]
    missing_wcs_fields: tuple[str, ...]
    missing_observer_fields: tuple[str, ...]
    missing_orientation_fields: tuple[str, ...]

    @property
    def has_complete_wcs(self) -> bool:
        return not self.missing_wcs_fields

    @property
    def has_observer_geometry(self) -> bool:
        return not self.missing_observer_fields

    @property
    def has_orientation(self) -> bool:
        return not self.missing_orientation_fields

    @property
    def ready_for_heliographic_projection(self) -> bool:
        """Conservative gate, not a claim that a transform is implemented."""
        return (
            self.has_complete_wcs
            and self.has_observer_geometry
            and self.has_orientation
        )


def _header_values(root: ElementTree.Element) -> dict[str, str]:
    fits = next(
        (element for element in root.iter() if element.tag.rsplit("}", 1)[-1].lower() == "fits"),
        None,
    )
    if fits is None:
        raise ValueError("JP2 XML header не содержит секцию <fits>.")

    values: dict[str, str] = {}
    for element in fits:
        key = element.tag.rsplit("}", 1)[-1].strip().upper()
        value = (element.text or "").strip()
        if key and value:
            values[key] = value
    if not values:
        raise ValueError("Секция <fits> не содержит значений заголовка.")
    return values


def parse_helioviewer_jp2_header(xml_header: str | bytes) -> AIAWCSMetadata:
    """Parse the FITS XML section and report missing transform inputs.

    Values are preserved as strings: units and conventions must be interpreted
    by a later, separately tested coordinate-transform implementation.
    """
    if not xml_header:
        raise ValueError("Пустой XML-заголовок JP2.")
    try:
        root = ElementTree.fromstring(xml_header)
    except ElementTree.ParseError as exc:
        raise ValueError("Helioviewer вернул некорректный XML-заголовок JP2.") from exc

    values = _header_values(root)
    missing_wcs = tuple(key for key in _WCS_REQUIRED if key not in values)
    missing_observer_items = [
        key for key in _OBSERVER_REQUIRED if key not in values
    ]
    # AIA headers may provide CRLT_OBS (Carrington B0) without HGLT_OBS.
    # These keywords encode the same observer-latitude angle; accept either.
    if not any(key in values for key in _OBSERVER_LATITUDE_ALIASES):
        missing_observer_items.append("HGLT_OBS or CRLT_OBS")
    missing_observer = tuple(missing_observer_items)
    has_crota = "CROTA2" in values
    has_pc_matrix = all(key in values for key in ("PC1_1", "PC1_2", "PC2_1", "PC2_2"))
    has_cd_matrix = all(key in values for key in ("CD1_1", "CD1_2", "CD2_1", "CD2_2"))
    has_matrix = has_pc_matrix or has_cd_matrix
    missing_orientation = () if has_crota or has_matrix else ("CROTA2 or PC/CD matrix",)

    # Reject non-finite numeric values early without coercing the stored header.
    numeric_keys = {
        "CRPIX1", "CRPIX2", "CRVAL1", "CRVAL2", "CDELT1", "CDELT2",
        "DSUN_OBS", "HGLT_OBS", "CRLT_OBS", "CRLN_OBS", "CROTA2",
        "PC1_1", "PC1_2", "PC2_1", "PC2_2",
        "CD1_1", "CD1_2", "CD2_1", "CD2_2",
    }
    for key in numeric_keys.intersection(values):
        try:
            number = float(values[key])
        except ValueError as exc:
            raise ValueError(f"Некорректное числовое поле FITS: {key}.") from exc
        if not isfinite(number):
            raise ValueError(f"Неконечное числовое поле FITS: {key}.")

    return AIAWCSMetadata(
        fits_header=values,
        missing_wcs_fields=missing_wcs,
        missing_observer_fields=missing_observer,
        missing_orientation_fields=missing_orientation,
    )
