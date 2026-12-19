import pytest

from tools.aia304_mask_sensitivity import summarize_sweep


def make_report():
    def item(x, spans):
        return {
            "center_dx_rsun": x, "center_dy_rsun": 0.0,
            "bbox_width_rsun": 0.002, "bbox_height_rsun": 0.002,
            "pixels": 2, "confidence": 0.7, "mask_row_spans": spans,
        }
    native = [item(0.0, [[10, 10, 11]]), item(0.01, [[10, 13, 14]])]
    hv = [item(0.001, [[10, 10, 11]])]
    empty = {"bright_off_limb": [], "dark_on_disk": []}
    return {
        "frames": [{
            "image_id": 123,
            "detector": {
                "native_locally_resampled": {"candidates": {
                    "bright_off_limb": native, "dark_on_disk": []
                }},
                "helioviewer_download_1024": {"candidates": {
                    "bright_off_limb": hv, "dark_on_disk": []
                }},
            },
            "geometry": {
                "native_resampled": {"radius": 1000},
                "helioviewer_1024": {"radius": 1000},
            },
        }]
    }


def test_sweep_reports_baseline_and_parameter_sensitivity():
    result = summarize_sweep(make_report(), [0.0, 0.003, 0.015], [0.005, 0.03])
    assert result["baseline_included"] is True
    assert len(result["results"]) == 6
    strict = next(item for item in result["results"]
                  if item["gap_threshold_rsun"] == 0.0
                  and item["match_distance_rsun"] == 0.005)
    baseline = next(item for item in result["results"]
                    if item["gap_threshold_rsun"] == 0.015
                    and item["match_distance_rsun"] == 0.03)
    assert strict["features"]["bright_off_limb"]["native_groups"] == 2
    assert baseline["features"]["bright_off_limb"]["native_groups"] == 1
    assert baseline["features"]["bright_off_limb"]["matched_groups"] == 1


def test_sweep_rejects_empty_or_negative_thresholds():
    with pytest.raises(ValueError):
        summarize_sweep(make_report(), [], [0.03])
    with pytest.raises(ValueError):
        summarize_sweep(make_report(), [0.01], [-0.01])


def test_adjusted_rand_index_detects_same_and_different_partitions():
    from tools.aia304_mask_sensitivity import adjusted_rand_index

    assert adjusted_rand_index([[0, 1], [2, 3]], [[0, 1], [2, 3]]) == pytest.approx(1.0)
    assert adjusted_rand_index([[0, 1], [2, 3]], [[0, 2], [1, 3]]) == pytest.approx(-0.5)


def test_adjusted_rand_index_validates_component_identity_and_small_samples():
    from tools.aia304_mask_sensitivity import adjusted_rand_index

    with pytest.raises(ValueError):
        adjusted_rand_index([[0, 1]], [[0, 2]])
    assert adjusted_rand_index([[0]], [[0]]) is None
