import pytest

from solar_wind.analysis.solar_geometry import solar_disk_geometry_from_header


def test_aia_detector_coordinates_and_pixel_radius():
    geometry = solar_disk_geometry_from_header({
        "X0": 511.5, "Y0": 510.5, "R_SUN": 475.2,
    })
    assert geometry.center_x == 511.5
    assert geometry.center_y == 510.5
    assert geometry.radius == 475.2
    assert "X0/Y0" in geometry.source


def test_wcs_reference_pixel_is_converted_from_one_based():
    geometry = solar_disk_geometry_from_header({
        "CRPIX1": 512.5, "CRPIX2": 512.5,
        "CRVAL1": 0.0, "CRVAL2": 0.0,
        "SOLAR_R": 475.0,
    })
    assert geometry.center_x == 511.5
    assert geometry.center_y == 511.5
    assert geometry.radius == 475.0


def test_apparent_radius_and_plate_scale_produce_pixel_radius():
    geometry = solar_disk_geometry_from_header({
        "X0": 511.5, "Y0": 511.5,
        "RSUN_OBS": 960.0, "CDELT1": -0.6, "CDELT2": 0.6,
    })
    assert geometry.radius == pytest.approx(1600.0)


def test_does_not_guess_center_from_ambiguous_crpix():
    with pytest.raises(ValueError, match="центр диска"):
        solar_disk_geometry_from_header({
            "CRPIX1": 512.5, "CRPIX2": 512.5,
            "CRVAL1": 12.0, "CRVAL2": -4.0, "R_SUN": 475.0,
        })


def test_rejects_missing_radius():
    with pytest.raises(ValueError, match="радиус диска"):
        solar_disk_geometry_from_header({"X0": 10, "Y0": 10})

def test_helioviewer_metadata_uses_one_based_reference_pixel():
    from solar_wind.analysis.solar_geometry import (
        solar_disk_geometry_from_helioviewer,
    )

    geometry = solar_disk_geometry_from_helioviewer({
        "id": 123,
        "date": "2026-12-19 00:00:02",
        "width": 4096,
        "height": 4096,
        "refPixelX": 2048.5,
        "refPixelY": 2048.5,
        "rsun": 1581.4,
    })
    assert geometry.center_x == 2047.5
    assert geometry.center_y == 2047.5
    assert geometry.radius == 1581.4
    assert "Helioviewer" in geometry.source


def test_helioviewer_metadata_rejects_missing_or_invalid_fields():
    from solar_wind.analysis.solar_geometry import (
        solar_disk_geometry_from_helioviewer,
    )

    with pytest.raises(ValueError, match="refPixelX"):
        solar_disk_geometry_from_helioviewer({"width": 4096})
    with pytest.raises(ValueError, match="некорректную геометрию"):
        solar_disk_geometry_from_helioviewer({
            "width": 4096, "height": 4096,
            "refPixelX": 0.5, "refPixelY": 2048.5, "rsun": 1500,
        })



def test_scales_geometry_to_resized_image_coordinates():
    from solar_wind.analysis.solar_geometry import (
        SolarDiskGeometry,
        scale_solar_disk_geometry,
    )

    scaled = scale_solar_disk_geometry(
        SolarDiskGeometry(2047.5, 2047.5, 1580.0, "Helioviewer"),
        source_width=4096,
        source_height=4096,
        target_width=1024,
        target_height=1024,
    )
    assert scaled.center_x == 511.875
    assert scaled.center_y == 511.875
    assert scaled.radius == 395.0


def test_rejects_nonuniform_image_resize():
    from solar_wind.analysis.solar_geometry import (
        SolarDiskGeometry,
        scale_solar_disk_geometry,
    )

    with pytest.raises(ValueError, match="неодинаковым масштабом"):
        scale_solar_disk_geometry(
            SolarDiskGeometry(100, 100, 80, "test"),
            source_width=200,
            source_height=200,
            target_width=100,
            target_height=80,
        )
