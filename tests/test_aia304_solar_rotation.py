import pytest

pytest.importorskip("astropy")
pytest.importorskip("sunpy")

from tools.aia304_solar_rotation import (
    mask_centroid,
    match_rotated_adjacent,
    rotate_surface_pixel,
)


def header(date_obs):
    return {
        "CTYPE1": "HPLN-TAN", "CTYPE2": "HPLT-TAN",
        "CUNIT1": "arcsec", "CUNIT2": "arcsec",
        "CRPIX1": "512.5", "CRPIX2": "512.5",
        "CRVAL1": "0", "CRVAL2": "0",
        "CDELT1": "0.6", "CDELT2": "0.6",
        "DATE-OBS": date_obs,
        "DSUN_OBS": "147100000000",
        "HGLT_OBS": "5.2", "CRLN_OBS": "120.3",
        "CROTA2": "0", "RSUN_REF": "695700000",
    }


def candidate(x, y):
    return {
        "center_x": x, "center_y": y,
        "mask_row_spans": [[int(y), int(x), int(x)]],
    }


def test_mask_centroid_uses_exact_inclusive_row_spans():
    item = {"center_x": 9, "center_y": 9,
            "mask_row_spans": [[2, 1, 3], [3, 4, 5]]}
    assert mask_centroid(item) == pytest.approx((3.0, 2.4))


def test_rotation_corrected_projection_round_trips_near_disk_center():
    first = header("2026-12-17T00:00:00.000")
    second = header("2026-12-17T06:00:00.000")
    x, y = rotate_surface_pixel(511.5, 511.5, first, second)
    assert 400.0 < x < 700.0
    assert 400.0 < y < 620.0


def test_rotation_corrected_matching_returns_projection_metadata():
    first = header("2026-12-17T00:00:00.000")
    second = header("2026-12-17T06:00:00.000")
    result = match_rotated_adjacent(
        [candidate(511.5, 511.5)],
        [candidate(511.5, 511.5)],
        first, second, 406.0, 1.0,
    )
    assert result["rotation_model"] == "snodgrass"
    assert result["previous_candidates"] == 1
    assert result["proximity_edges"] == 1
    assert result["one_to_one_links"] == 1


def test_rejects_out_of_order_frames_and_invalid_headers():
    first = header("2026-12-17T06:00:00.000")
    second = header("2026-12-17T00:00:00.000")
    with pytest.raises(ValueError, match="строго упорядочены"):
        rotate_surface_pixel(511.5, 511.5, first, second)
    bad = dict(first)
    bad.pop("DSUN_OBS")
    with pytest.raises(ValueError, match="DSUN_OBS"):
        rotate_surface_pixel(511.5, 511.5, bad, second)


def test_rejects_off_limb_candidate_for_surface_rotation():
    first = header("2026-12-17T00:00:00.000")
    second = header("2026-12-17T06:00:00.000")
    # At this synthetic plate scale, a point far beyond the limb cannot
    # intersect the solar surface under make_3d().
    with pytest.raises(ValueError):
        rotate_surface_pixel(2500.0, 511.5, first, second)

def test_comparison_header_rescales_reference_pixel_and_plate_scale():
    from tools.aia304_solar_rotation import _comparison_header

    original = header("2026-12-17T00:00:00.000")
    original.update({"CRPIX1": "2048.5", "CRPIX2": "2048.5",
                    "CDELT1": "0.6", "CDELT2": "0.6",
                    "NAXIS1": "4096", "NAXIS2": "4096"})
    frame = {"wcs": original, "native_size": [4096, 4096],
             "comparison_size": [1024, 1024]}
    scaled = _comparison_header(frame)
    assert float(scaled["CRPIX1"]) == pytest.approx(512.5)
    assert float(scaled["CRPIX2"]) == pytest.approx(512.5)
    assert float(scaled["CDELT1"]) == pytest.approx(2.4)
    assert scaled["NAXIS1"] == "1024"

def test_wcs_parser_ignores_non_wcs_metadata_strings():
    from tools.aia304_solar_rotation import _wcs

    noisy = header("2026-12-17T00:00:00.000")
    noisy.update({
        "SIMPLE": "1", "BITPIX": "16", "NAXIS": "2",
        "ORIGIN": "SDO", "INSTRUME": "AIA_4",
        "QUALITY": "1073741824", "HISTORY": "instrument metadata",
    })
    parsed = _wcs(noisy)
    assert parsed.pixel_n_dim == 2
    assert parsed.world_n_dim == 2
