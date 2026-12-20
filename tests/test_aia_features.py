from solar_wind.analysis.aia_features import detect_aia304_candidates


def _image(width=64, height=64, background=100):
    return bytearray([background] * (width * height))


def _paint(pixels, width, x0, y0, x1, y1, value):
    for y in range(y0, y1):
        for x in range(x0, x1):
            pixels[y * width + x] = value


def test_detects_bright_off_limb_and_dark_on_disk_candidates():
    width = height = 64
    pixels = _image()
    # Disk centered at (32, 32), radius 18; use a bright uniform disk.
    for y in range(height):
        for x in range(width):
            if (x - 32) ** 2 + (y - 32) ** 2 <= 18 ** 2:
                pixels[y * width + x] = 150
    _paint(pixels, width, 32, 8, 36, 12, 250)   # off-limb bright structure
    _paint(pixels, width, 29, 29, 34, 31, 5)   # on-disk dark structure

    result = detect_aia304_candidates(
        bytes(pixels), width, height, center_x=32, center_y=32, radius=18,
        min_component_pixels=4,
    )

    assert result.prominences
    assert result.filaments
    assert result.prominences[0].kind == "prominence_candidate"
    assert result.filaments[0].kind == "filament_candidate"


def test_rejects_mismatched_pixel_buffer():
    try:
        detect_aia304_candidates(b"abc", 4, 4, center_x=2, center_y=2, radius=1)
    except ValueError as exc:
        assert "Размеры" in str(exc)
    else:
        raise AssertionError("Ожидалась ошибка размера массива")


def test_empty_image_returns_no_candidates():
    pixels = bytes([80] * (64 * 64))
    result = detect_aia304_candidates(
        pixels, 64, 64, center_x=32, center_y=32, radius=18,
    )
    assert result.prominences == ()
    assert result.filaments == ()


def test_discards_small_isolated_bright_and_dark_noise():
    width = height = 64
    pixels = _image()
    # Three-pixel components are below the default minimum area.
    _paint(pixels, width, 32, 8, 35, 9, 255)
    _paint(pixels, width, 31, 31, 34, 32, 0)

    result = detect_aia304_candidates(
        bytes(pixels), width, height, center_x=32, center_y=32, radius=18,
    )

    assert result.prominences == ()
    assert result.filaments == ()


def test_candidate_confidence_is_bounded_and_positive():
    width = height = 64
    pixels = _image()
    for y in range(height):
        for x in range(width):
            if (x - 32) ** 2 + (y - 32) ** 2 <= 18 ** 2:
                pixels[y * width + x] = 150
    _paint(pixels, width, 32, 8, 36, 12, 250)
    _paint(pixels, width, 29, 29, 34, 31, 5)

    result = detect_aia304_candidates(
        bytes(pixels), width, height, center_x=32, center_y=32, radius=18,
        min_component_pixels=4,
    )

    assert 0 < result.prominences[0].confidence <= 1
    assert 0 < result.filaments[0].confidence <= 1


def test_rejects_non_finite_disk_geometry():
    import math

    pixels = bytes([80] * (64 * 64))
    try:
        detect_aia304_candidates(
            pixels, 64, 64, center_x=math.nan, center_y=32, radius=18,
        )
    except ValueError as exc:
        assert "конечной" in str(exc)
    else:
        raise AssertionError("Ожидалась ошибка неконечной геометрии")


def test_radial_background_gradient_does_not_create_candidates():
    width = height = 96
    center = 48
    radius = 27
    pixels = bytearray(width * height)
    for y in range(height):
        for x in range(width):
            distance = ((x - center) ** 2 + (y - center) ** 2) ** 0.5
            # Smooth radial brightness trend without localized structures.
            value = int(75 + min(55, distance * 0.65))
            pixels[y * width + x] = value

    result = detect_aia304_candidates(
        bytes(pixels), width, height,
        center_x=center, center_y=center, radius=radius,
    )

    assert result.prominences == ()
    assert result.filaments == ()


def test_rejects_components_touching_image_crop_edge():
    width = height = 64
    pixels = _image(width, height, background=100)
    _paint(pixels, width, 0, 20, 5, 25, 255)

    result = detect_aia304_candidates(
        bytes(pixels), width, height,
        center_x=18, center_y=32, radius=18,
        min_component_pixels=4,
    )

    assert result.prominences == ()



def test_angular_background_gradient_does_not_create_candidates():
    from math import atan2, pi

    width = height = 256
    center = 128
    radius = 70
    pixels = bytearray(width * height)
    for y in range(height):
        for x in range(width):
            angle = (atan2(y - center, x - center) + pi) / (2 * pi)
            distance = ((x - center) ** 2 + (y - center) ** 2) ** 0.5
            # Smooth angular and radial coronal glow, without local structures.
            value = int(65 + 25 * angle + min(45, distance * 0.45))
            pixels[y * width + x] = min(255, value)

    result = detect_aia304_candidates(
        bytes(pixels), width, height,
        center_x=center, center_y=center, radius=radius,
    )

    assert result.prominences == ()


def test_localized_off_limb_bright_structure_survives_angular_background():
    width = height = 128
    center = 64
    radius = 34
    pixels = bytearray([90] * (width * height))
    # A compact bright structure just outside the east limb.
    _paint(pixels, width, 101, 59, 107, 66, 245)

    result = detect_aia304_candidates(
        bytes(pixels), width, height,
        center_x=center, center_y=center, radius=radius,
        min_component_pixels=5,
    )

    assert result.prominences
    assert any(item.x >= 100 for item in result.prominences)



def test_rejects_broad_tangential_limb_arc():
    width = height = 192
    center = 96
    radius = 52
    pixels = bytearray([90] * (width * height))
    # Bright vertical arc at the east limb: tangentially broad, radially thin.
    _paint(pixels, width, 151, 48, 158, 145, 245)

    result = detect_aia304_candidates(
        bytes(pixels), width, height,
        center_x=center, center_y=center, radius=radius,
        min_component_pixels=5,
    )

    assert result.prominences == ()


def test_keeps_compact_radial_prominence_candidate():
    width = height = 192
    center = 96
    radius = 52
    pixels = bytearray([90] * (width * height))
    # Compact feature extending outward from the east limb.
    _paint(pixels, width, 148, 91, 166, 99, 245)

    result = detect_aia304_candidates(
        bytes(pixels), width, height,
        center_x=center, center_y=center, radius=radius,
        min_component_pixels=5,
    )

    assert result.prominences


def test_ignores_bright_chromospheric_rim_inside_inner_off_limb_margin():
    width = height = 96
    center = 48
    radius = 27
    pixels = bytearray([90] * (width * height))
    # A narrow bright ring immediately outside the supplied disk radius.
    # It represents the 304 Å limb halo, not a localized off-limb structure.
    for y in range(height):
        for x in range(width):
            distance = ((x - center) ** 2 + (y - center) ** 2) ** 0.5
            if radius * 1.02 <= distance <= radius * 1.05:
                pixels[y * width + x] = 255

    result = detect_aia304_candidates(
        bytes(pixels), width, height,
        center_x=center, center_y=center, radius=radius,
    )

    assert result.prominences == ()

def test_explicit_threshold_overrides_are_reported_without_changing_defaults():
    width = height = 64
    pixels = _image(width, height, background=100)
    result = detect_aia304_candidates(
        bytes(pixels), width, height,
        center_x=32, center_y=32, radius=18,
        bright_threshold_override=150.25,
        dark_threshold_override=111.75,
    )
    assert result.bright_threshold == 150.25
    assert result.dark_threshold == 111.75


def test_threshold_overrides_must_be_finite():
    import math

    import pytest

    pixels = bytes([80] * (64 * 64))
    with pytest.raises(ValueError, match="конечным"):
        detect_aia304_candidates(
            pixels, 64, 64, center_x=32, center_y=32, radius=18,
            dark_threshold_override=math.nan,
        )
