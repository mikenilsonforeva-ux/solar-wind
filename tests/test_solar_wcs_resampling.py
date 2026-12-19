import pytest

from solar_wind.analysis.solar_wcs_resampling import rescale_fits_wcs_header


def _header():
    return {
        "NAXIS1": 4096,
        "NAXIS2": 4096,
        "CRPIX1": "2048.5",
        "CRPIX2": "2048.5",
        "CRVAL1": "0.0",
        "CRVAL2": "0.0",
        "CDELT1": "0.60000002",
        "CDELT2": "0.60000002",
        "CROTA2": "0.0",
    }


def test_rescale_header_preserves_reference_world_coordinate_and_disk_center():
    scaled = rescale_fits_wcs_header(
        _header(), source_width=4096, source_height=4096,
        target_width=1024, target_height=1024,
    )

    # FITS CRPIX remains one-based; the corresponding zero-based image
    # coordinate is 511.875, matching Helioviewer's scaled refPixel geometry.
    assert scaled["CRPIX1"] == pytest.approx(512.875)
    assert scaled["CRPIX2"] == pytest.approx(512.875)
    assert scaled["CDELT1"] == pytest.approx(2.40000008)
    assert scaled["CDELT2"] == pytest.approx(2.40000008)
    assert scaled["NAXIS1"] == 1024
    assert scaled["NAXIS2"] == 1024
    assert scaled["CROTA2"] == "0.0"


def test_rescale_header_uses_cd_matrix_when_present():
    header = _header()
    for key in ("CDELT1", "CDELT2"):
        header.pop(key)
    header.update({
        "CD1_1": "-0.6", "CD1_2": "0.0",
        "CD2_1": "0.0", "CD2_2": "0.6",
    })

    scaled = rescale_fits_wcs_header(
        header, source_width=4096, source_height=4096,
        target_width=1024, target_height=1024,
    )
    assert scaled["CD1_1"] == pytest.approx(-2.4)
    assert scaled["CD2_2"] == pytest.approx(2.4)
    assert "CDELT1" not in scaled


def test_rescale_header_rejects_nonuniform_resize():
    with pytest.raises(ValueError, match="одинаковом масштабе"):
        rescale_fits_wcs_header(
            _header(), source_width=4096, source_height=2048,
            target_width=1024, target_height=1024,
        )


def test_rescale_header_rejects_incomplete_cd_matrix():
    header = _header()
    header["CD1_1"] = "0.6"
    with pytest.raises(ValueError, match="Матрица CD"):
        rescale_fits_wcs_header(
            header, source_width=4096, source_height=4096,
            target_width=1024, target_height=1024,
        )
