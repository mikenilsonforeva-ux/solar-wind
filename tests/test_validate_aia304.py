from tools.validate_aia304 import candidate_detail_page_ranges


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
