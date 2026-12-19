"""Conservative frame-to-frame association of AIA contrast candidates.

This is image-plane persistence analysis, not solar-coordinate tracking or
physical event identification. It deliberately does not compensate for solar
rotation, projection, or differential rotation.
"""
from __future__ import annotations

from math import atan2, degrees, hypot
from typing import Any


def _polar(candidate: dict[str, Any], frame: dict[str, Any]) -> tuple[float, float]:
    geometry = frame["disk_geometry"]
    center_x = float(geometry["center_x"])
    center_y = float(geometry["center_y"])
    radius = float(geometry["radius"])
    if radius <= 0:
        raise ValueError("Радиус солнечного диска должен быть положительным.")
    x = float(candidate["x"]) + float(candidate["width"]) / 2.0
    y = float(candidate["y"]) + float(candidate["height"]) / 2.0
    dx, dy = x - center_x, y - center_y
    angle = degrees(atan2(dy, dx)) % 360.0
    radial_coordinate = hypot(dx, dy) / radius
    return angle, radial_coordinate


def _angular_distance(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def build_candidate_tracks(
    frames: list[dict[str, Any]],
    *,
    kind: str = "bright_off_limb",
    max_angular_distance_deg: float = 12.0,
    max_radial_distance_rsun: float = 0.08,
) -> list[dict[str, Any]]:
    """Associate candidates in adjacent frames using polar image coordinates.

    Matching is one-to-one and greedy by the smallest normalized distance.
    Tracks are not bridged across missing frames. Thresholds are deliberately
    permissive screening tolerances and are not calibrated physical limits.
    """
    if max_angular_distance_deg <= 0 or max_radial_distance_rsun <= 0:
        raise ValueError("Пределы сопоставления должны быть положительными.")

    tracks: list[dict[str, Any]] = []
    previous_indices: list[int] = []
    seen_image_ids: set[Any] = set()
    duplicate_sequence_indices: set[int] = set()

    for frame_index, frame in enumerate(frames):
        sequence_index = int(frame.get("sequence_index", frame_index))
        image_id = frame.get("image_id")
        if image_id is not None and image_id in seen_image_ids:
            # A repeated nearest-image result is not an independent observation.
            duplicate_sequence_indices.add(sequence_index)
            continue
        if image_id is not None:
            seen_image_ids.add(image_id)
        candidates = frame.get("candidates", {}).get(kind, [])
        current: list[tuple[int, float, float]] = [
            (index, *_polar(candidate, frame))
            for index, candidate in enumerate(candidates)
        ]
        possible: list[tuple[float, float, int, int]] = []
        for track_index in previous_indices:
            previous = tracks[track_index]["observations"][-1]
            skipped_indices = set(range(previous["sequence_index"] + 1, sequence_index))
            if not skipped_indices.issubset(duplicate_sequence_indices):
                continue
            for candidate_index, angle, radial in current:
                da = _angular_distance(previous["polar_angle_deg"], angle)
                dr = abs(previous["radial_coordinate_rsun"] - radial)
                if da <= max_angular_distance_deg and dr <= max_radial_distance_rsun:
                    cost = (da / max_angular_distance_deg) ** 2 + (
                        dr / max_radial_distance_rsun
                    ) ** 2
                    possible.append((cost, da + dr, track_index, candidate_index))

        assigned_tracks: set[int] = set()
        assigned_candidates: set[int] = set()
        matches: dict[int, int] = {}
        for _, _, track_index, candidate_index in sorted(possible):
            if track_index in assigned_tracks or candidate_index in assigned_candidates:
                continue
            assigned_tracks.add(track_index)
            assigned_candidates.add(candidate_index)
            matches[candidate_index] = track_index

        current_track_indices: list[int] = []
        for candidate_index, angle, radial in current:
            candidate = candidates[candidate_index]
            observation = {
                "frame_index": frame_index,
                "sequence_index": sequence_index,
                "requested_at": frame.get("requested_at"),
                "observed_at": frame.get("observed_at"),
                "image_id": frame.get("image_id"),
                "candidate_index": candidate_index,
                "x": candidate["x"],
                "y": candidate["y"],
                "width": candidate["width"],
                "height": candidate["height"],
                "pixels": candidate["pixels"],
                "confidence": candidate["confidence"],
                "polar_angle_deg": round(angle, 3),
                "radial_coordinate_rsun": round(radial, 5),
            }
            if candidate_index in matches:
                track_index = matches[candidate_index]
                tracks[track_index]["observations"].append(observation)
            else:
                track_index = len(tracks)
                tracks.append({
                    "track_id": f"{kind}-{track_index + 1:03d}",
                    "kind": kind,
                    "observations": [observation],
                })
            current_track_indices.append(track_index)
        previous_indices = current_track_indices

    for track in tracks:
        observations = track["observations"]
        track["frame_count"] = len(observations)
        track["first_observed_at"] = observations[0]["observed_at"]
        track["last_observed_at"] = observations[-1]["observed_at"]
        radial_values = [item["radial_coordinate_rsun"] for item in observations]
        reference_angle = observations[0]["polar_angle_deg"]
        unwrapped_angles = [
            reference_angle
            + ((item["polar_angle_deg"] - reference_angle + 180.0) % 360.0 - 180.0)
            for item in observations
        ]
        track["max_contrast_score"] = round(
            max(item["confidence"] for item in observations), 5
        )
        track["radial_summary_rsun"] = {
            "min": round(min(radial_values), 5),
            "max": round(max(radial_values), 5),
            "span": round(max(radial_values) - min(radial_values), 5),
        }
        track["angular_span_deg"] = round(
            max(unwrapped_angles) - min(unwrapped_angles), 3
        )
        track["association_status"] = (
            "repeated_image_plane_candidate"
            if len(observations) > 1
            else "single_frame_candidate"
        )
    return tracks
