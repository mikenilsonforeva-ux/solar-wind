import pytest

pytest.importorskip("astropy")
pytest.importorskip("sunpy")

from solar_wind.analysis.solar_coordinates import pixel_to_heliographic_surface


def _aia_header():
    return {
        "CTYPE1": "HPLN-TAN",
        "CTYPE2": "HPLT-TAN",
        "CUNIT1": "arcsec",
        "CUNIT2": "arcsec",
        "CRPIX1": "2048.50",
        "CRPIX2": "2048.50",
        "CRVAL1": "0.0",
        "CRVAL2": "0.0",
        "CDELT1": "0.60000002",
        "CDELT2": "0.60000002",
        "CROTA2": "0.0",
        "DATE-OBS": "2026-12-17T23:59:53.129",
        "DSUN_OBS": "1.4719477e+11",
        "RSUN_REF": "6.9600000e+08",
        "RSUN_OBS": "975.31207",
        "CRLN_OBS": "345.94641",
        "CRLT_OBS": "-1.2558221",
    }


def test_aia_reference_pixel_maps_to_sub_observer_surface_point():
    result = pixel_to_heliographic_surface(
        511.875, 511.875, _aia_header(),
        source_width=4096, source_height=4096,
        image_width=1024, image_height=1024,
    )

    assert result.hpc_tx_arcsec == pytest.approx(0.0, abs=1e-6)
    assert result.hpc_ty_arcsec == pytest.approx(0.0, abs=1e-6)
    # The reference pixel is the apparent disk center. With the observer
    # supplied in the HGS frame required by SunPy, its surface longitude is 0.
    assert result.stonyhurst_lon_deg == pytest.approx(0.0, abs=1e-5)
    assert result.stonyhurst_lat_deg == pytest.approx(-1.2558221, abs=1e-4)
    assert result.carrington_lon_deg == pytest.approx(345.94641, abs=0.02)
    assert result.carrington_lat_deg == pytest.approx(-1.2558221, abs=1e-4)


def test_off_limb_pixel_is_not_assigned_a_photospheric_coordinate():
    with pytest.raises(ValueError, match="вне солнечного диска"):
        pixel_to_heliographic_surface(
            511.875 + 430, 511.875, _aia_header(),
            source_width=4096, source_height=4096,
            image_width=1024, image_height=1024,
        )


def test_non_finite_pixel_is_rejected():
    with pytest.raises(ValueError, match="конечными"):
        pixel_to_heliographic_surface(
            float("nan"), 511.875, _aia_header(),
            source_width=4096, source_height=4096,
            image_width=1024, image_height=1024,
        )
