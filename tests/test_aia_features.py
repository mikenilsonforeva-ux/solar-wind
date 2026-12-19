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
