import pytest

from tools.aia304_candidate_grouping import group_candidates, match_groups


def candidate(x, y, w=0.01, h=0.01, pixels=10):
    return {
        "center_dx_rsun": x, "center_dy_rsun": y,
        "bbox_width_rsun": w, "bbox_height_rsun": h,
        "pixels": pixels, "confidence": 0.2,
    }


def test_group_candidates_merges_touching_or_nearby_boxes():
    items = [candidate(0.0, 0.0), candidate(0.019, 0.0), candidate(0.2, 0.0)]
    groups = group_candidates(items, 0.01)
    assert len(groups) == 2
    merged = next(group for group in groups if group["component_count"] == 2)
    assert merged["sum_component_pixels"] == 20
    assert merged["bbox_width_rsun"] == pytest.approx(0.029)


def test_group_candidates_keeps_separated_boxes_and_empty_input():
    assert len(group_candidates([candidate(0, 0), candidate(0.1, 0)], 0.01)) == 2
    assert group_candidates([], 0.01) == []


def test_group_candidates_rejects_negative_threshold():
    with pytest.raises(ValueError):
        group_candidates([], -0.1)


def test_match_groups_is_one_to_one_and_distance_limited():
    left = [candidate(0, 0), candidate(0.01, 0)]
    right = [candidate(0.002, 0)]
    result = match_groups(left, right, 0.02)
    assert result["matches"] == 1
    assert result["left_unmatched"] == 1
    assert result["right_unmatched"] == 0


def test_match_groups_rejects_negative_distance():
    with pytest.raises(ValueError):
        match_groups([], [], -1)
