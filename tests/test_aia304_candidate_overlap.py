import pytest

from tools.aia304_candidate_overlap import compare_candidates, mask_overlap


def candidate(spans, x=0.0, y=0.0):
    return {
        "mask_row_spans": spans,
        "center_dx_rsun": x,
        "center_dy_rsun": y,
    }


def test_exact_mask_overlap_metrics_for_inclusive_spans():
    result = mask_overlap(candidate([[4, 2, 4]]), candidate([[4, 3, 5]]))
    assert result["left_pixels_from_spans"] == 3
    assert result["right_pixels_from_spans"] == 3
    assert result["intersection_pixels"] == 2
    assert result["union_pixels"] == 4
    assert result["iou"] == pytest.approx(0.5)
    assert result["dice"] == pytest.approx(2 / 3)
    assert result["smaller_mask_coverage"] == pytest.approx(2 / 3)


def test_mask_overlap_handles_multiple_rows_and_empty_masks():
    a = candidate([[1, 1, 2], [2, 5, 6]])
    b = candidate([[1, 2, 3], [3, 5, 5]])
    result = mask_overlap(a, b)
    assert result["intersection_pixels"] == 1
    assert result["union_pixels"] == 6
    assert mask_overlap(candidate([]), candidate([]))["iou"] == 0.0


def test_mask_overlap_rejects_malformed_spans():
    with pytest.raises(ValueError):
        mask_overlap(candidate([[1, 5, 2]]), candidate([[1, 1, 1]]))


def test_reports_one_to_many_split_and_many_to_one_merge():
    native = [
        candidate([[10, 10, 14]], x=0.0),
        candidate([[20, 20, 24]], x=0.1),
    ]
    hv = [
        candidate([[10, 10, 11]], x=0.0),
        candidate([[10, 13, 14]], x=0.0),
        candidate([[20, 20, 24]], x=0.1),
    ]
    result = compare_candidates(native, hv)
    assert result["overlap_edges"] == 3
    assert result["one_to_one_matches"] == 2
    assert result["native_split_candidates"] == [
        {"native_candidate_index": 0, "overlapping_helioviewer_indices": [0, 1]}
    ]
    assert result["helioviewer_merge_candidates"] == []
    assert result["native_without_overlap"] == []
    assert result["helioviewer_without_overlap"] == []


def test_detects_merge_and_keeps_nearest_centroid_for_nonoverlap():
    native = [candidate([[3, 2, 3]], x=0.0), candidate([[3, 4, 5]], x=0.01)]
    hv = [candidate([[3, 2, 5]], x=0.005), candidate([[30, 30, 31]], x=0.2)]
    result = compare_candidates(native, hv)
    assert len(result["helioviewer_merge_candidates"]) == 1
    assert result["helioviewer_merge_candidates"][0]["overlapping_native_indices"] == [0, 1]
    assert result["helioviewer_without_overlap"] == [1]
    assert result["nearest_centroid_without_overlap_filter"]["helioviewer_to_native"][1]["candidate_index"] == 1


def test_reports_nearby_centroids_even_when_masks_do_not_overlap():
    result = compare_candidates(
        [candidate([[1, 1, 2]], x=0.0)],
        [candidate([[1, 20, 21]], x=0.01)],
        max_centroid_distance_rsun=0.02,
    )
    assert result["overlap_edges"] == 0
    assert result["nearby_nonoverlap_pairs"] == [{
        "native_candidate_index": 0,
        "helioviewer_candidate_index": 0,
        "centroid_distance_rsun": pytest.approx(0.01),
    }]


def test_iou_threshold_sensitivity_recomputes_one_to_one_pairs():
    native = [candidate([[1, 1, 10]])]
    helioviewer = [
        candidate([[1, 1, 1]]),
        candidate([[1, 1, 5]]),
    ]
    result = compare_candidates(native, helioviewer)
    sensitivity = result["iou_threshold_sensitivity"]
    assert sensitivity["0.10"]["overlap_edges"] == 2
    assert sensitivity["0.10"]["one_to_one_pairs"] == 1
    assert sensitivity["0.25"]["overlap_edges"] == 1
    assert sensitivity["0.25"]["one_to_one_pairs"] == 1
    assert sensitivity["0.50"]["overlap_edges"] == 1
    assert sensitivity["0.50"]["one_to_one_pairs"] == 1
