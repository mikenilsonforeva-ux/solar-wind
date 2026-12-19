"""Experimental spatial grouping of fragmented AIA 304 candidates.

Grouping is a diagnostic only: it does not alter detector output or claim that
nearby components are one physical solar structure.
"""
from __future__ import annotations

import argparse
import json
from math import hypot
from pathlib import Path


def _bbox_gap(a: dict, b: dict) -> float:
    """Euclidean gap between two axis-aligned boxes, in solar radii."""
    ax0, ay0 = a["center_dx_rsun"] - a["bbox_width_rsun"] / 2, a["center_dy_rsun"] - a["bbox_height_rsun"] / 2
    ax1, ay1 = a["center_dx_rsun"] + a["bbox_width_rsun"] / 2, a["center_dy_rsun"] + a["bbox_height_rsun"] / 2
    bx0, by0 = b["center_dx_rsun"] - b["bbox_width_rsun"] / 2, b["center_dy_rsun"] - b["bbox_height_rsun"] / 2
    bx1, by1 = b["center_dx_rsun"] + b["bbox_width_rsun"] / 2, b["center_dy_rsun"] + b["bbox_height_rsun"] / 2
    dx = max(0.0, ax0 - bx1, bx0 - ax1)
    dy = max(0.0, ay0 - by1, by0 - ay1)
    return hypot(dx, dy)


def group_candidates(candidates: list[dict], gap_threshold_rsun: float) -> list[dict]:
    """Connected-component grouping by bbox-to-bbox gap.

    This is single-linkage: a chain of close boxes can form a wider group.
    The returned center is the bounding-box center, not an intensity centroid.
    """
    if gap_threshold_rsun < 0:
        raise ValueError("gap_threshold_rsun must be non-negative")
    count = len(candidates)
    parents = list(range(count))

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def union(left: int, right: int) -> None:
        a, b = root(left), root(right)
        if a != b:
            parents[b] = a

    for i in range(count):
        for j in range(i + 1, count):
            if _bbox_gap(candidates[i], candidates[j]) <= gap_threshold_rsun:
                union(i, j)

    clusters: dict[int, list[dict]] = {}
    for index, candidate in enumerate(candidates):
        clusters.setdefault(root(index), []).append(candidate)

    groups = []
    for members in clusters.values():
        x0 = min(c["center_dx_rsun"] - c["bbox_width_rsun"] / 2 for c in members)
        x1 = max(c["center_dx_rsun"] + c["bbox_width_rsun"] / 2 for c in members)
        y0 = min(c["center_dy_rsun"] - c["bbox_height_rsun"] / 2 for c in members)
        y1 = max(c["center_dy_rsun"] + c["bbox_height_rsun"] / 2 for c in members)
        groups.append({
            "component_count": len(members),
            "center_dx_rsun": (x0 + x1) / 2,
            "center_dy_rsun": (y0 + y1) / 2,
            "bbox_width_rsun": x1 - x0,
            "bbox_height_rsun": y1 - y0,
            "sum_component_pixels": sum(c["pixels"] for c in members),
            "max_component_confidence": max(c["confidence"] for c in members),
        })
    return sorted(groups, key=lambda g: (g["center_dy_rsun"], g["center_dx_rsun"]))


def match_groups(left: list[dict], right: list[dict], max_center_distance_rsun: float) -> dict:
    """Greedy one-to-one nearest-center matching, with an explicit distance cap."""
    if max_center_distance_rsun < 0:
        raise ValueError("max_center_distance_rsun must be non-negative")
    edges = []
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            distance = hypot(
                a["center_dx_rsun"] - b["center_dx_rsun"],
                a["center_dy_rsun"] - b["center_dy_rsun"],
            )
            if distance <= max_center_distance_rsun:
                edges.append((distance, i, j))
    edges.sort()
    used_left, used_right, matches = set(), set(), []
    for distance, i, j in edges:
        if i in used_left or j in used_right:
            continue
        used_left.add(i)
        used_right.add(j)
        matches.append({"left_index": i, "right_index": j, "center_distance_rsun": distance})
    distances = sorted(m["center_distance_rsun"] for m in matches)
    median = distances[(len(distances) - 1) // 2] if distances else None
    return {
        "matches": len(matches),
        "left_unmatched": len(left) - len(used_left),
        "right_unmatched": len(right) - len(used_right),
        "median_match_center_distance_rsun": median,
        "pairs": matches,
    }


def analyze_report(report: dict, gap_threshold_rsun: float, match_distance_rsun: float) -> dict:
    output_frames = []
    for frame in report["frames"]:
        detector = frame["detector"]
        sides = {}
        for kind in ("bright_off_limb", "dark_on_disk"):
            local = detector["native_locally_resampled"]["candidates"][kind]
            helioviewer = detector["helioviewer_download_1024"]["candidates"][kind]
            local_groups = group_candidates(local, gap_threshold_rsun)
            hv_groups = group_candidates(helioviewer, gap_threshold_rsun)
            sides[kind] = {
                "local_components": len(local),
                "local_groups": len(local_groups),
                "helioviewer_components": len(helioviewer),
                "helioviewer_groups": len(hv_groups),
                "group_matches": match_groups(local_groups, hv_groups, match_distance_rsun),
                "local_group_records": local_groups,
                "helioviewer_group_records": hv_groups,
            }
        output_frames.append({"image_id": frame["image_id"], "features": sides})
    return {
        "method": "single-linkage grouping by axis-aligned bounding-box gap; greedy one-to-one center matching",
        "gap_threshold_rsun": gap_threshold_rsun,
        "match_center_distance_rsun": match_distance_rsun,
        "source_image_ids": report.get("image_ids", []),
        "limitations": [
            "Experimental spatial grouping only; not a physical event classifier.",
            "Single-linkage can chain several components into one extended group.",
            "Bounding boxes can overlap even when underlying pixel masks do not.",
            "Summed component pixels may double-count overlapping bounding boxes but not component pixels.",
            "Grouping and matching do not modify detector outputs or production thresholds.",
        ],
        "frames": output_frames,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Candidate-level comparison report.json")
    parser.add_argument("--gap-threshold-rsun", type=float, default=0.015)
    parser.add_argument("--match-distance-rsun", type=float, default=0.03)
    parser.add_argument("--output", type=Path, default=Path("aia304-grouping-report.json"))
    args = parser.parse_args()
    source = json.loads(args.report.read_text(encoding="utf-8"))
    result = analyze_report(source, args.gap_threshold_rsun, args.match_distance_rsun)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Отчёт группировки: {args.output}")
    print(f"Порог зазора: {args.gap_threshold_rsun:.4f} R☉; радиус сопоставления: {args.match_distance_rsun:.4f} R☉")
    for frame in result["frames"]:
        print(f"[{frame['image_id']}]")
        for kind, values in frame["features"].items():
            matches = values["group_matches"]
            print(
                f"  {kind}: local {values['local_components']}→{values['local_groups']}; "
                f"Helioviewer {values['helioviewer_components']}→{values['helioviewer_groups']}; "
                f"совпадений групп={matches['matches']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
