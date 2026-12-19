import pytest

from tools.aia304_mask_stability import group_mask_candidates, match_groups


def candidate(x, spans, pixels=3):
    return {
        "center_dx_rsun": x, "center_dy_rsun": 0.0,
        "bbox_width_rsun": 0.002, "bbox_height_rsun": 0.002,
        "pixels": pixels, "confidence": 0.5, "mask_row_spans": spans,
    }


def test_exact_mask_grouping_joins_nearby_masks():
    items = [candidate(0.0, [[10, 10, 11]]), candidate(0.01, [[10, 13, 14]])]
    groups = group_mask_candidates(items, 0.002, 1000)
    assert len(groups) == 1
    assert groups[0]["component_count"] == 2


def test_exact_mask_grouping_keeps_distant_masks_separate():
    items = [candidate(0.0, [[10, 10, 11]]), candidate(0.01, [[10, 30, 31]])]
    assert len(group_mask_candidates(items, 0.002, 1000)) == 2


def test_mask_grouping_rejects_missing_masks_and_invalid_geometry():
    with pytest.raises(ValueError):
        group_mask_candidates([{"center_dx_rsun": 0}], 0.01, 100)
    with pytest.raises(ValueError):
        group_mask_candidates([], 0.01, 0)


def test_matching_is_one_to_one_and_respects_distance_cap():
    left = [{"center_dx_rsun": 0.0, "center_dy_rsun": 0.0, "component_count": 2}]
    right = [
        {"center_dx_rsun": 0.01, "center_dy_rsun": 0.0, "component_count": 1},
        {"center_dx_rsun": 0.02, "center_dy_rsun": 0.0, "component_count": 3},
    ]
    result = match_groups(left, right, 0.015)
    assert result["matches"] == 1
    assert result["native_unmatched"] == 0
    assert result["helioviewer_unmatched"] == 1
    assert result["pairs"][0]["component_count_delta"] == -1


def test_matching_empty_inputs_has_null_fractions():
    result = match_groups([], [], 0.03)
    assert result["matches"] == 0
    assert result["native_match_fraction"] is None
    assert result["helioviewer_match_fraction"] is None


def test_groups_and_matches_preserve_original_candidate_indices():
    items = [
        candidate(0.0, [[10, 10, 11]]),
        candidate(0.01, [[10, 13, 14]]),
        candidate(0.5, [[10, 90, 91]]),
    ]
    groups = group_mask_candidates(items, 0.002, 1000)
    assert sorted(index for group in groups for index in group["candidate_indices"]) == [0, 1, 2]
    assert sorted(tuple(group["candidate_indices"]) for group in groups) == [(0, 1), (2,)]
