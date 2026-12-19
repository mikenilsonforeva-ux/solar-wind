"""Explore candidate continuity across the ordered AIA 304 image sequence.

Links are based on normalized centroid proximity between adjacent snapshots.
They are diagnostic tracks, not confirmed physical event identities.
"""
from __future__ import annotations

import argparse
import json
from math import hypot
from pathlib import Path

try:
    from .aia304_solar_rotation import track_surface_sequence
except ImportError:
    from aia304_solar_rotation import track_surface_sequence


FEATURES = ("bright_off_limb", "dark_on_disk")
SOURCES = ("native_locally_resampled", "helioviewer_download_1024")


def _distance(left: dict, right: dict) -> float:
    return hypot(
        left["center_dx_rsun"] - right["center_dx_rsun"],
        left["center_dy_rsun"] - right["center_dy_rsun"],
    )


def match_adjacent(previous: list[dict], current: list[dict],
                   max_distance_rsun: float) -> dict:
    """Find proximity edges and a deterministic greedy one-to-one assignment."""
    if max_distance_rsun < 0:
        raise ValueError("max_distance_rsun must be non-negative")
    edges = []
    left_degree = [0] * len(previous)
    right_degree = [0] * len(current)
    for i, a in enumerate(previous):
        for j, b in enumerate(current):
            distance = _distance(a, b)
            if distance <= max_distance_rsun:
                left_degree[i] += 1
                right_degree[j] += 1
                edges.append({
                    "previous_candidate_index": i,
                    "current_candidate_index": j,
                    "centroid_distance_rsun": distance,
                    "previous_pixels": a.get("pixels"),
                    "current_pixels": b.get("pixels"),
                    "previous_confidence": a.get("confidence"),
                    "current_confidence": b.get("confidence"),
                })
    edges.sort(key=lambda edge: (
        edge["centroid_distance_rsun"],
        edge["previous_candidate_index"],
        edge["current_candidate_index"],
    ))
    used_left: set[int] = set()
    used_right: set[int] = set()
    pairs = []
    for edge in edges:
        i = edge["previous_candidate_index"]
        j = edge["current_candidate_index"]
        if i in used_left or j in used_right:
            continue
        used_left.add(i)
        used_right.add(j)
        pairs.append(edge)
    return {
        "previous_candidates": len(previous),
        "current_candidates": len(current),
        "proximity_edges": len(edges),
        "one_to_one_links": len(pairs),
        "previous_without_link": [i for i, degree in enumerate(left_degree) if degree == 0],
        "current_without_link": [j for j, degree in enumerate(right_degree) if degree == 0],
        "ambiguous_previous": [
            {"candidate_index": i, "nearby_current_indices": [
                edge["current_candidate_index"] for edge in edges
                if edge["previous_candidate_index"] == i
            ]}
            for i, degree in enumerate(left_degree) if degree > 1
        ],
        "ambiguous_current": [
            {"candidate_index": j, "nearby_previous_indices": [
                edge["previous_candidate_index"] for edge in edges
                if edge["current_candidate_index"] == j
            ]}
            for j, degree in enumerate(right_degree) if degree > 1
        ],
        "pairs": pairs,
    }


def track_sequence(frames: list[dict], max_distance_rsun: float,
                   source: str, feature: str) -> dict:
    """Build adjacent-frame tracks; no gap bridging or cross-source linking."""
    if not frames:
        raise ValueError("at least one frame is required")
    if source not in SOURCES or feature not in FEATURES:
        raise ValueError("unknown source or feature")
    candidate_frames = [
        frame["detector"][source]["candidates"][feature] for frame in frames
    ]
    transitions = []
    for index in range(len(frames) - 1):
        transitions.append({
            "from_image_id": frames[index]["image_id"],
            "to_image_id": frames[index + 1]["image_id"],
            **match_adjacent(candidate_frames[index], candidate_frames[index + 1],
                             max_distance_rsun),
        })

    # Each candidate belongs to exactly one track. Tracks continue only over
    # a one-to-one link in the immediately following snapshot.
    tracks = []
    active_by_candidate = {}
    for candidate_index in range(len(candidate_frames[0])):
        track = {
            "track_id": len(tracks),
            "observations": [{
                "image_id": frames[0]["image_id"],
                "candidate_index": candidate_index,
                "center_dx_rsun": candidate_frames[0][candidate_index]["center_dx_rsun"],
                "center_dy_rsun": candidate_frames[0][candidate_index]["center_dy_rsun"],
                "pixels": candidate_frames[0][candidate_index].get("pixels"),
                "confidence": candidate_frames[0][candidate_index].get("confidence"),
            }],
        }
        tracks.append(track)
        active_by_candidate[candidate_index] = track["track_id"]

    for transition_index, transition in enumerate(transitions):
        next_active = {}
        next_frame_index = transition_index + 1
        for pair in transition["pairs"]:
            old_index = pair["previous_candidate_index"]
            new_index = pair["current_candidate_index"]
            track_id = active_by_candidate[old_index]
            candidate = candidate_frames[next_frame_index][new_index]
            tracks[track_id]["observations"].append({
                "image_id": frames[next_frame_index]["image_id"],
                "candidate_index": new_index,
                "center_dx_rsun": candidate["center_dx_rsun"],
                "center_dy_rsun": candidate["center_dy_rsun"],
                "pixels": candidate.get("pixels"),
                "confidence": candidate.get("confidence"),
                "step_displacement_rsun": pair["centroid_distance_rsun"],
            })
            next_active[new_index] = track_id
        for candidate_index, candidate in enumerate(candidate_frames[next_frame_index]):
            if candidate_index in next_active:
                continue
            track_id = len(tracks)
            tracks.append({
                "track_id": track_id,
                "observations": [{
                    "image_id": frames[next_frame_index]["image_id"],
                    "candidate_index": candidate_index,
                    "center_dx_rsun": candidate["center_dx_rsun"],
                    "center_dy_rsun": candidate["center_dy_rsun"],
                    "pixels": candidate.get("pixels"),
                    "confidence": candidate.get("confidence"),
                }],
            })
            next_active[candidate_index] = track_id
        active_by_candidate = next_active

    lengths = [len(track["observations"]) for track in tracks]
    return {
        "source": source,
        "feature": feature,
        "max_step_distance_rsun": max_distance_rsun,
        "snapshot_image_ids": [frame["image_id"] for frame in frames],
        "candidate_counts": [len(items) for items in candidate_frames],
        "transitions": transitions,
        "tracks": tracks,
        "summary": {
            "track_count": len(tracks),
            "tracks_observed_in_2_or_more_snapshots": sum(length >= 2 for length in lengths),
            "tracks_observed_in_3_or_more_snapshots": sum(length >= 3 for length in lengths),
            "tracks_spanning_all_snapshots": sum(length == len(frames) for length in lengths),
            "max_observations_per_track": max(lengths, default=0),
            "mean_observations_per_track": (
                sum(lengths) / len(lengths) if lengths else 0.0
            ),
        },
        "limitations": [
            "Candidate indices are local to one image and are not persistent identities.",
            "Links use centroid proximity only; no temporal image registration, mask motion model, or solar-rotation correction is applied.",
            "The input report does not carry explicit observation timestamps, so intervals are ordered snapshots, not calibrated rates.",
            "Greedy one-to-one matching is deterministic but not globally optimal.",
            "Proximity links and tracks are exploratory hypotheses, not confirmed physical structures.",
            "Unmatched candidates start new tracks; missing observations are not bridged.",
        ],
    }


def analyze(report: dict, thresholds=(0.02, 0.04, 0.06, 0.10, 0.15)) -> dict:
    if len(report.get("frames", [])) < 2:
        raise ValueError("at least two ordered frames are required")
    if not thresholds or any(value < 0 for value in thresholds):
        raise ValueError("thresholds must be non-empty and non-negative")
    results = {}
    for source in SOURCES:
        results[source] = {}
        for feature in FEATURES:
            results[source][feature] = {
                f"{threshold:.3f}": track_sequence(
                    report["frames"], threshold, source, feature
                )
                for threshold in thresholds
            }
    return {
        "method": "adjacent-snapshot normalized-centroid proximity; greedy one-to-one links",
        "thresholds_rsun": list(thresholds),
        "image_ids": report.get("image_ids", []),
        "sources_are_tracked_independently": True,
        "results": results,
        "solar_rotation_corrected_dark_on_disk": {
            source: {
                f"{threshold:.3f}": track_surface_sequence(
                    report["frames"], threshold, source, model="snodgrass"
                )
                for threshold in thresholds
            }
            for source in SOURCES
        },
        "limitations": [
            "This is temporal continuity screening, not an event classifier or ground-truth validation.",
            "Exact DATE-OBS values and per-image FITS/WCS headers are embedded for solar-rotation-corrected on-disk analysis.",
            "Solar-surface propagation uses SunPy WCS projection and the Snodgrass differential-rotation model for on-disk candidates only; image registration and structure evolution are not modeled.",
            "Threshold sweeps expose parameter sensitivity; they do not select an optimal threshold.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--thresholds", default="0.02,0.04,0.06,0.10,0.15")
    parser.add_argument("--output", type=Path, default=Path("aia304-temporal-continuity.json"))
    args = parser.parse_args()
    try:
        thresholds = tuple(float(value) for value in args.thresholds.split(","))
    except ValueError:
        parser.error("thresholds must be comma-separated numbers")
    if not thresholds or any(value < 0 for value in thresholds):
        parser.error("thresholds must be non-empty and non-negative")
    result = analyze(json.loads(args.report.read_text(encoding="utf-8")), thresholds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Отчёт временной непрерывности: {args.output}")
    for source, features in result["results"].items():
        for feature, sweeps in features.items():
            summary = {
                threshold: item["summary"]
                for threshold, item in sweeps.items()
            }
            print(f"{source}/{feature}: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
