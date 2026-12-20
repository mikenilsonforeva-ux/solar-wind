from solar_wind.analysis.aia_features import FeatureCandidate
from tools.validate_aia304 import candidate_detail_page_ranges, candidate_record


def test_candidate_detail_pages_split_before_qt_dimension_limit():
    ranges = candidate_detail_page_ranges(1422)

    assert ranges == [(0, 1200), (1200, 1422)]
    assert all(end - start <= 4 * 300 for start, end in ranges)


def test_candidate_detail_pages_cover_each_tile_once():
    ranges = candidate_detail_page_ranges(2401, columns=5, max_rows=100)

    covered = [index for start, end in ranges for index in range(start, end)]

    assert covered == list(range(2401))
    assert len(ranges) == 5


def test_candidate_detail_pages_empty_input():
    assert candidate_detail_page_ranges(0) == []


def test_candidate_detail_pages_reject_invalid_limits():
    import pytest

    with pytest.raises(ValueError):
        candidate_detail_page_ranges(10, columns=0)
    with pytest.raises(ValueError):
        candidate_detail_page_ranges(10, max_rows=0)
    with pytest.raises(ValueError):
        candidate_detail_page_ranges(-1)


def test_candidate_record_reports_size_in_solar_radius_units():
    candidate = FeatureCandidate(
        kind="prominence_candidate",
        x=10,
        y=20,
        width=4,
        height=8,
        pixels=16,
        confidence=0.25,
    )

    record = candidate_record(candidate, solar_radius_pixels=100.0)

    import math

    assert math.isclose(
        record["area_fraction_of_solar_disk"],
        16 / (math.pi * 100.0 ** 2),
    )
    assert record["bbox_width_solar_radii"] == 0.04
    assert record["bbox_height_solar_radii"] == 0.08
    assert record["confidence_interpretation"].endswith("not a probability")
