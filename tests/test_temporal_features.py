from solar_wind.analysis.temporal_features import build_candidate_tracks


def _frame(image_id, observed_at, candidates, center=(100.0, 100.0), radius=50.0):
    return {
        "image_id": image_id,
        "observed_at": observed_at,
        "requested_at": observed_at,
        "disk_geometry": {
            "center_x": center[0],
            "center_y": center[1],
            "radius": radius,
        },
        "candidates": {
            "bright_off_limb": candidates,
            "dark_on_disk": [],
        },
    }


def _candidate(x, y, width=8, height=8):
    return {
        "x": x, "y": y, "width": width, "height": height,
        "pixels": width * height, "confidence": 0.1,
    }


def test_associates_same_candidate_across_adjacent_frames():
    frames = [
        _frame(1, "t0", [_candidate(148, 96)]),
        _frame(2, "t1", [_candidate(149, 97)]),
    ]

    tracks = build_candidate_tracks(frames)

    assert len(tracks) == 1
    assert tracks[0]["frame_count"] == 2
    assert tracks[0]["association_status"] == "repeated_image_plane_candidate"
    assert [item["image_id"] for item in tracks[0]["observations"]] == [1, 2]
    assert tracks[0]["radial_summary_rsun"]["span"] >= 0
    assert tracks[0]["angular_span_deg"] >= 0


def test_does_not_associate_candidates_outside_angular_tolerance():
    frames = [
        _frame(1, "t0", [_candidate(148, 96)]),
        _frame(2, "t1", [_candidate(96, 148)]),
    ]

    tracks = build_candidate_tracks(frames)

    assert len(tracks) == 2
    assert all(track["frame_count"] == 1 for track in tracks)


def test_matching_is_one_to_one_when_two_candidates_compete():
    frames = [
        _frame(1, "t0", [_candidate(148, 96)]),
        _frame(2, "t1", [_candidate(147, 96), _candidate(149, 96)]),
    ]

    tracks = build_candidate_tracks(frames)

    assert len(tracks) == 2
    assert sorted(track["frame_count"] for track in tracks) == [1, 2]


def test_does_not_bridge_missing_frame():
    frames = [
        _frame(1, "t0", [_candidate(148, 96)]),
        _frame(2, "t1", []),
        _frame(3, "t2", [_candidate(148, 96)]),
    ]

    tracks = build_candidate_tracks(frames)

    assert len(tracks) == 2
    assert all(track["frame_count"] == 1 for track in tracks)


def test_supports_dark_candidate_collection():
    frame = _frame(1, "t0", [])
    frame["candidates"]["dark_on_disk"] = [_candidate(120, 100)]

    tracks = build_candidate_tracks([frame], kind="dark_on_disk")

    assert len(tracks) == 1
    assert tracks[0]["kind"] == "dark_on_disk"
    assert tracks[0]["observations"][0]["radial_coordinate_rsun"] < 1.0



def test_duplicate_helioviewer_image_id_is_not_counted_twice():
    frames = [
        _frame(7, "t0", [_candidate(148, 96)]),
        _frame(7, "t1", [_candidate(148, 96)]),
        _frame(8, "t2", [_candidate(149, 96)]),
    ]

    tracks = build_candidate_tracks(frames)

    assert len(tracks) == 1
    assert tracks[0]["frame_count"] == 2
    assert [item["image_id"] for item in tracks[0]["observations"]] == [7, 8]



def test_does_not_bridge_failed_requested_frame():
    first = _frame(1, "t0", [_candidate(148, 96)])
    last = _frame(3, "t2", [_candidate(148, 96)])
    first["sequence_index"] = 1
    last["sequence_index"] = 3

    tracks = build_candidate_tracks([first, last])

    assert len(tracks) == 2
    assert all(track["frame_count"] == 1 for track in tracks)
