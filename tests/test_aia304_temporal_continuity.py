import pytest

from tools.aia304_temporal_continuity import analyze, match_adjacent, track_sequence


def candidate(x, y=0.0, pixels=10):
    return {
        "center_dx_rsun": x,
        "center_dy_rsun": y,
        "pixels": pixels,
        "confidence": 0.5,
    }


def frame(image_id, native_bright, native_dark=None, hv_bright=None, hv_dark=None):
    def source(bright, dark):
        return {"candidates": {
            "bright_off_limb": bright,
            "dark_on_disk": dark or [],
        }}
    return {
        "image_id": image_id,
        "detector": {
            "native_locally_resampled": source(native_bright, native_dark),
            "helioviewer_download_1024": source(
                hv_bright if hv_bright is not None else native_bright,
                hv_dark if hv_dark is not None else native_dark,
            ),
        },
    }


def test_adjacent_matching_reports_ambiguity_and_one_to_one_links():
    result = match_adjacent(
        [candidate(0.0), candidate(0.01)],
        [candidate(0.005), candidate(0.2)],
        0.02,
    )
    assert result["proximity_edges"] == 2
    assert result["one_to_one_links"] == 1
    assert result["ambiguous_current"] == [{
        "candidate_index": 0,
        "nearby_previous_indices": [0, 1],
    }]


def test_tracks_continue_only_across_adjacent_one_to_one_links():
    frames = [
        frame(1, [candidate(0.0), candidate(0.5)]),
        frame(2, [candidate(0.01), candidate(0.51)]),
        frame(3, [candidate(0.02), candidate(0.9)]),
    ]
    result = track_sequence(
        frames, 0.03, "native_locally_resampled", "bright_off_limb"
    )
    assert result["summary"]["tracks_observed_in_2_or_more_snapshots"] == 2
    assert result["summary"]["tracks_observed_in_3_or_more_snapshots"] == 1
    assert result["summary"]["tracks_spanning_all_snapshots"] == 0
    assert [len(track["observations"]) for track in result["tracks"]] == [3, 2, 1]


def test_no_candidate_tracks_and_single_frame_validation():
    frames = [frame(1, []), frame(2, [])]
    result = track_sequence(
        frames, 0.1, "native_locally_resampled", "dark_on_disk"
    )
    assert result["tracks"] == []
    assert result["summary"]["track_count"] == 0
    with pytest.raises(ValueError):
        track_sequence([], 0.1, "native_locally_resampled", "dark_on_disk")


def test_analysis_sweeps_thresholds_and_keeps_sources_separate():
    report = {"image_ids": [1, 2], "frames": [
        frame(1, [candidate(0.0)], hv_bright=[candidate(0.4)]),
        frame(2, [candidate(0.01)], hv_bright=[candidate(0.41)]),
    ]}
    result = analyze(report, thresholds=(0.02, 0.1))
    native = result["results"]["native_locally_resampled"]["bright_off_limb"]
    hv = result["results"]["helioviewer_download_1024"]["bright_off_limb"]
    assert native["0.020"]["summary"]["tracks_spanning_all_snapshots"] == 1
    assert hv["0.020"]["summary"]["tracks_spanning_all_snapshots"] == 1
    assert native["0.020"]["tracks"][0]["observations"][0]["center_dx_rsun"] == 0.0
    assert hv["0.020"]["tracks"][0]["observations"][0]["center_dx_rsun"] == 0.4


def test_rejects_negative_threshold():
    with pytest.raises(ValueError):
        analyze({"frames": [frame(1, []), frame(2, [])]}, thresholds=(-0.1,))
