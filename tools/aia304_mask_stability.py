"""Compare exact pixel-mask groups across native-resampled and Helioviewer AIA 304 products.

This is a resolution-stability diagnostic, not a physical event association.
"""
from __future__ import annotations

import argparse
import json
from math import hypot
from pathlib import Path

try:
    from .aia304_chain_diagnostics import _mask_gap_pixels
except ImportError:  # Direct execution
    from aia304_chain_diagnostics import _mask_gap_pixels


def group_mask_candidates(candidates: list[dict], gap_threshold_rsun: float,
                          solar_radius_pixels: float) -> list[dict]:
    """Group components by exact mask-to-mask distance and summarize each group."""
    if gap_threshold_rsun < 0 or solar_radius_pixels <= 0:
        raise ValueError("invalid mask gap threshold or solar radius")
    if any("mask_row_spans" not in item for item in candidates):
        raise ValueError("candidate report does not contain pixel masks")

    parents = list(range(len(candidates)))

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    threshold_px = gap_threshold_rsun * solar_radius_pixels
    for i, left in enumerate(candidates):
        for j in range(i + 1, len(candidates)):
            if _mask_gap_pixels(left, candidates[j]) <= threshold_px:
                a, b = root(i), root(j)
                if a != b:
                    parents[b] = a

    clusters: dict[int, list[dict]] = {}
    for index, item in enumerate(candidates):
        clusters.setdefault(root(index), []).append(item)

    groups = []
    for members in clusters.values():
        x0 = min(item["center_dx_rsun"] - item["bbox_width_rsun"] / 2 for item in members)
        x1 = max(item["center_dx_rsun"] + item["bbox_width_rsun"] / 2 for item in members)
        y0 = min(item["center_dy_rsun"] - item["bbox_height_rsun"] / 2 for item in members)
        y1 = max(item["center_dy_rsun"] + item["bbox_height_rsun"] / 2 for item in members)
        groups.append({
            "candidate_indices": [
                index for index, candidate in enumerate(candidates)
                if candidate in members
            ],
            "component_count": len(members),
            "center_dx_rsun": (x0 + x1) / 2,
            "center_dy_rsun": (y0 + y1) / 2,
            "bbox_width_rsun": x1 - x0,
            "bbox_height_rsun": y1 - y0,
            "sum_component_pixels": sum(item["pixels"] for item in members),
            "max_component_confidence": max(item["confidence"] for item in members),
        })
    return sorted(groups, key=lambda item: (item["center_dy_rsun"], item["center_dx_rsun"]))


def match_groups(left: list[dict], right: list[dict],
                 max_center_distance_rsun: float) -> dict:
    """Greedy one-to-one nearest-center matching with a hard distance cap."""
    if max_center_distance_rsun < 0:
        raise ValueError("max_center_distance_rsun must be non-negative")
    edges = []
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            distance = hypot(a["center_dx_rsun"] - b["center_dx_rsun"],
                             a["center_dy_rsun"] - b["center_dy_rsun"])
            if distance <= max_center_distance_rsun:
                edges.append((distance, i, j))
    edges.sort()
    used_left, used_right, pairs = set(), set(), []
    for distance, i, j in edges:
        if i in used_left or j in used_right:
            continue
        used_left.add(i)
        used_right.add(j)
        pairs.append({
            "native_group_index": i,
            "helioviewer_group_index": j,
            "center_distance_rsun": distance,
            "native_component_count": left[i]["component_count"],
            "helioviewer_component_count": right[j]["component_count"],
            "component_count_delta": right[j]["component_count"] - left[i]["component_count"],
            "native_candidate_indices": left[i].get("candidate_indices", []),
            "helioviewer_candidate_indices": right[j].get("candidate_indices", []),
        })
    distances = sorted(pair["center_distance_rsun"] for pair in pairs)
    return {
        "matches": len(pairs),
        "native_unmatched": len(left) - len(used_left),
        "helioviewer_unmatched": len(right) - len(used_right),
        "native_match_fraction": len(pairs) / len(left) if left else None,
        "helioviewer_match_fraction": len(pairs) / len(right) if right else None,
        "median_center_distance_rsun": distances[(len(distances) - 1) // 2] if distances else None,
        "pairs": pairs,
    }


def analyze(report: dict, gap_threshold_rsun: float,
            match_distance_rsun: float) -> dict:
    frames = []
    for frame in report["frames"]:
        sides = {}
        for kind in ("bright_off_limb", "dark_on_disk"):
            local = frame["detector"]["native_locally_resampled"]["candidates"][kind]
            hv = frame["detector"]["helioviewer_download_1024"]["candidates"][kind]
            local_radius = frame["geometry"]["native_resampled"]["radius"]
            hv_radius = frame["geometry"]["helioviewer_1024"]["radius"]
            local_groups = group_mask_candidates(local, gap_threshold_rsun, local_radius)
            hv_groups = group_mask_candidates(hv, gap_threshold_rsun, hv_radius)
            sides[kind] = {
                "native_components": len(local),
                "native_mask_groups": len(local_groups),
                "helioviewer_components": len(hv),
                "helioviewer_mask_groups": len(hv_groups),
                "matches": match_groups(local_groups, hv_groups, match_distance_rsun),
                "native_groups": local_groups,
                "helioviewer_groups": hv_groups,
            }
        frames.append({"image_id": frame["image_id"], "features": sides})
    return {
        "method": "exact pixel-mask single-linkage grouping, followed by greedy one-to-one normalized-center matching",
        "gap_threshold_rsun": gap_threshold_rsun,
        "match_center_distance_rsun": match_distance_rsun,
        "source_image_ids": report.get("image_ids", []),
        "limitations": [
            "A spatial match is not proof that two detections represent the same physical solar structure.",
            "Mask proximity is not proof of magnetic connectivity or event identity.",
            "Greedy center matching is a transparent diagnostic, not a globally optimal assignment.",
            "Native locally resampled and Helioviewer images may differ in encoding, interpolation, registration, and processing.",
            "This analysis does not modify detector output or production thresholds.",
        ],
        "frames": frames,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--gap-threshold-rsun", type=float, default=0.015)
    parser.add_argument("--match-distance-rsun", type=float, default=0.03)
    parser.add_argument("--output", type=Path, default=Path("aia304-mask-stability.json"))
    args = parser.parse_args()
    if args.gap_threshold_rsun < 0 or args.match_distance_rsun < 0:
        parser.error("distance thresholds must be non-negative")
    result = analyze(json.loads(args.report.read_text(encoding="utf-8")),
                     args.gap_threshold_rsun, args.match_distance_rsun)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Отчёт устойчивости масок: {args.output}")
    for frame in result["frames"]:
        for kind, values in frame["features"].items():
            matches = values["matches"]
            print(f"[{frame['image_id']}] {kind}: "
                  f"native {values['native_components']}→{values['native_mask_groups']}; "
                  f"Helioviewer {values['helioviewer_components']}→{values['helioviewer_mask_groups']}; "
                  f"совпадений={matches['matches']}, "
                  f"unmatched={matches['native_unmatched']}/{matches['helioviewer_unmatched']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
