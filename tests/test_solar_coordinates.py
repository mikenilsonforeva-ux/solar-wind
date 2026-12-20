import pytest

pytest.importorskip("astropy")
pytest.importorskip("sunpy")

from solar_wind.analysis.solar_coordinates import pixel_to_heliographic_surface


def _aia_header(
    *,
    date_obs="2026-12-17T23:59:53.129",
    dsun_obs="1.4719477e+11",
    crln_obs="345.94641",
    crlt_obs="-1.2558221",
):
    return {
        "CTYPE1": "HPLN-TAN",
        "CTYPE2": "HPLT-TAN",
        "CUNIT1": "arcsec",
        "CUNIT2": "arcsec",
        "CRPIX1": "2048.50",
        "CRPIX2": "2048.50",
        "CRVAL1": 0.0,
        "CRVAL2": 0.0,
        "CDELT1": "0.60000002",
        "CDELT2": "0.60000002",
        "CROTA2": 0.0,
        "DATE-OBS": date_obs,
        "DSUN_OBS": dsun_obs,
        "RSUN_REF": "6.9600000e+08",
        "CRLN_OBS": crln_obs,
        "CRLT_OBS": crlt_obs,
    }


def _project_disk_center(header):
    return pixel_to_heliographic_surface(
        511.875, 511.875, header,
        source_width=4096, source_height=4096,
        image_width=1024, image_height=1024,
    )


def test_aia_reference_pixel_maps_to_sub_observer_surface_point():
    result = _project_disk_center(_aia_header())

    assert result.hpc_tx_arcsec == pytest.approx(0.0, abs=1e-6)
    assert result.hpc_ty_arcsec == pytest.approx(0.0, abs=1e-6)
    # The FITS observer keywords describe apparent Carrington geometry, while
    # HGS is evaluated at DATE-OBS. Their small light-time/frame offset means
    # the apparent disk center is near, but not mathematically identical to,
    # HGS longitude zero.
    assert abs(result.stonyhurst_lon_deg) < 0.02
    assert result.stonyhurst_lat_deg == pytest.approx(-1.2558221, abs=1e-4)
    assert result.carrington_lon_deg == pytest.approx(345.94641, abs=0.02)
    assert result.carrington_lat_deg == pytest.approx(-1.2558221, abs=1e-4)


@pytest.mark.parametrize(
    ("date_obs", "dsun_obs", "crln_obs", "crlt_obs"),
    [
        ("2026-12-17T23:59:53.129", "1.4719477e+11", "345.94641", "-1.2558221"),
        ("2026-12-18T06:00:05.131", "1.4724459e+11", "342.66132", "-1.2894283"),
        ("2026-12-18T12:00:17.129", "1.4722121e+11", "339.38382", "-1.3085370"),
        ("2026-12-18T18:00:05.129", "1.4716461e+11", "336.08176", "-1.3382735"),
        ("2026-12-19T00:00:05.129", "1.4718138e+11", "332.77023", "-1.3823407"),
    ],
)
def test_real_aia_validation_headers_map_disk_center_consistently(
    date_obs, dsun_obs, crln_obs, crlt_obs
):
    # These are the observer/WCS values from the five independently retrieved
    # Helioviewer JP2 headers in artifacts/aia304-wcs-validation/report.json.
    header = _aia_header(
        date_obs=date_obs,
        dsun_obs=dsun_obs,
        crln_obs=crln_obs,
        crlt_obs=crlt_obs,
    )
    result = _project_disk_center(header)

    assert result.hpc_tx_arcsec == pytest.approx(0.0, abs=1e-6)
    assert result.hpc_ty_arcsec == pytest.approx(0.0, abs=1e-6)
    assert abs(result.stonyhurst_lon_deg) < 0.02
    assert result.stonyhurst_lat_deg == pytest.approx(float(crlt_obs), abs=1e-4)
    assert result.carrington_lon_deg == pytest.approx(float(crln_obs), abs=0.02)
    assert result.carrington_lat_deg == pytest.approx(float(crlt_obs), abs=1e-4)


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



def test_aia_rsun_ref_is_used_for_surface_intersection():
    header = _aia_header()
    other_radius_header = dict(header)
    other_radius_header["RSUN_REF"] = "6.957e+08"

    kwargs = {
        "source_width": 4096, "source_height": 4096,
        "image_width": 1024, "image_height": 1024,
    }
    source_radius = pixel_to_heliographic_surface(620, 560, header, **kwargs)
    other_radius = pixel_to_heliographic_surface(620, 560, other_radius_header, **kwargs)

    assert (
        source_radius.stonyhurst_lon_deg,
        source_radius.stonyhurst_lat_deg,
    ) != pytest.approx(
        (other_radius.stonyhurst_lon_deg, other_radius.stonyhurst_lat_deg),
        abs=1e-10,
    )


@pytest.mark.parametrize("invalid_radius", ["0", "-1", "nan", "inf"])
def test_invalid_aia_rsun_ref_is_rejected(invalid_radius):
    header = _aia_header()
    header["RSUN_REF"] = invalid_radius

    with pytest.raises(ValueError, match="RSUN_REF"):
        _project_disk_center(header)
