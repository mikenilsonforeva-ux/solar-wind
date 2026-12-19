"""Quantify single-linkage chain growth in AIA 304 candidate grouping sweeps."""
from __future__ import annotations

import argparse
import json
from math import hypot
from pathlib import Path

try:
    from .aia304_candidate_grouping import _bbox_gap
except ImportError:  # Direct execution: python tools/aia304_chain_diagnostics.py
    from aia304_candidate_grouping import _bbox_gap


def summarize(candidates: list[dict], gap_threshold_rsun: float) -> dict:
    """Summarize groups and flag clusters whose diameter exceeds local link scale."""
    if gap_threshold_rsun < 0:
        raise ValueError("gap_threshold_rsun must be non-negative")
    parents = list(range(len(candidates)))

    def root(i: int) -> int:
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            if _bbox_gap(candidates[i], candidates[j]) <= gap_threshold_rsun:
                a, b = root(i), root(j)
                if a != b:
                    parents[b] = a

    clusters: dict[int, list[dict]] = {}
    for i, candidate in enumerate(candidates):
        clusters.setdefault(root(i), []).append(candidate)

    records = []
    for members in clusters.values():
        centers = [(c["center_dx_rsun"], c["center_dy_rsun"]) for c in members]
        diameter = max(
            (hypot(a[0] - b[0], a[1] - b[1])
             for index, a in enumerate(centers) for b in centers[index + 1:]),
            default=0.0,
        )
        x0 = min(c["center_dx_rsun"] - c["bbox_width_rsun"] / 2 for c in members)
        x1 = max(c["center_dx_rsun"] + c["bbox_width_rsun"] / 2 for c in members)
        y0 = min(c["center_dy_rsun"] - c["bbox_height_rsun"] / 2 for c in members)
        y1 = max(c["center_dy_rsun"] + c["bbox_height_rsun"] / 2 for c in members)
        records.append({
            "component_count": len(members),
            "member_center_diameter_rsun": diameter,
            "bbox_diagonal_rsun": hypot(x1 - x0, y1 - y0),
            "extended_chain": len(members) >= 3 and diameter > 2 * gap_threshold_rsun,
        })

    return {
        "group_count": len(records),
        "largest_group_components": max((g["component_count"] for g in records), default=0),
        "groups_with_3plus_components": sum(g["component_count"] >= 3 for g in records),
        "extended_chain_groups": sum(g["extended_chain"] for g in records),
        "max_member_center_diameter_rsun": max(
            (g["member_center_diameter_rsun"] for g in records), default=0.0
        ),
        "groups": records,
    }



def _mask_gap_pixels(left: dict, right: dict) -> float:
    """Exact minimum Euclidean distance between two masks encoded as row spans."""
    best2 = float("inf")
    for ly, lx0, lx1 in left["mask_row_spans"]:
        for ry, rx0, rx1 in right["mask_row_spans"]:
            dx = max(0, lx0 - rx1, rx0 - lx1)
            dy = abs(ly - ry)
            distance2 = dx * dx + dy * dy
            if distance2 < best2:
                best2 = distance2
                if best2 == 0:
                    return 0.0
    return best2 ** 0.5


def summarize_masks(candidates: list[dict], gap_threshold_rsun: float, solar_radius_pixels: float) -> dict:
    """Group candidates by exact pixel-mask distance, not bounding-box distance."""
    if gap_threshold_rsun < 0 or solar_radius_pixels <= 0:
        raise ValueError("invalid mask gap threshold or solar radius")
    if any("mask_row_spans" not in item for item in candidates):
        raise ValueError("candidate report does not contain pixel masks")
    parents = list(range(len(candidates)))
    def root(i: int) -> int:
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i
    threshold_px = gap_threshold_rsun * solar_radius_pixels
    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            if _mask_gap_pixels(candidates[i], candidates[j]) <= threshold_px:
                a, b = root(i), root(j)
                if a != b:
                    parents[b] = a
    clusters: dict[int, list[dict]] = {}
    for i, candidate in enumerate(candidates):
        clusters.setdefault(root(i), []).append(candidate)
    records = []
    for members in clusters.values():
        centers = [(c["center_dx_rsun"], c["center_dy_rsun"]) for c in members]
        diameter = max(
            (hypot(a[0] - b[0], a[1] - b[1]) for index, a in enumerate(centers) for b in centers[index + 1:]),
            default=0.0,
        )
        records.append({"component_count": len(members), "member_center_diameter_rsun": diameter})
    return {
        "group_count": len(records),
        "largest_group_components": max((g["component_count"] for g in records), default=0),
        "groups_with_3plus_components": sum(g["component_count"] >= 3 for g in records),
        "max_member_center_diameter_rsun": max((g["member_center_diameter_rsun"] for g in records), default=0.0),
        "groups": records,
    }


def analyze(report: dict, thresholds: list[float]) -> dict:
    frames = []
    for frame in report["frames"]:
        sides = {}
        for kind in ("bright_off_limb", "dark_on_disk"):
            sides[kind] = {}
            for side in ("native_locally_resampled", "helioviewer_download_1024"):
                candidates = frame["detector"][side]["candidates"][kind]
                sides[kind][side] = {
                    "bbox": {
                        str(threshold): summarize(candidates, threshold)
                        for threshold in thresholds
                    },
                    "pixel_mask": {
                        str(threshold): summarize_masks(
                            candidates, threshold,
                            frame["geometry"][
                                "native_resampled" if side == "native_locally_resampled" else "helioviewer_1024"
                            ]["radius"],
                        )
                        for threshold in thresholds
                    },
                }
        frames.append({"image_id": frame["image_id"], "sources": sides})
    return {
        "method": "parallel bbox-gap and exact pixel-mask-distance single-linkage; extent measured by component-center diameter",
        "thresholds_rsun": thresholds,
        "chain_flag_definition": "3+ components and member-center diameter greater than twice the bbox-gap threshold",
        "limitations": [
            "An extended-chain flag is a geometric warning, not proof of a false physical association.",
            "Pixel-mask proximity is not proof of magnetic connectivity or a common solar structure.",
            "This diagnostic does not change detector output or production thresholds.",
        ],
        "frames": frames,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--thresholds", default="0.005,0.01,0.015,0.02,0.03")
    parser.add_argument("--output", type=Path, default=Path("aia304-chain-diagnostics.json"))
    args = parser.parse_args()
    thresholds = [float(value) for value in args.thresholds.split(",")]
    if not thresholds or any(value < 0 for value in thresholds):
        parser.error("thresholds must be a comma-separated list of non-negative values")
    result = analyze(json.loads(args.report.read_text(encoding="utf-8")), thresholds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Отчёт диагностики цепочек: {args.output}")
    for threshold in thresholds:
        totals = {}
        for kind in ("bright_off_limb", "dark_on_disk"):
            totals[kind] = {"groups": 0, "extended_chains": 0, "largest": 0}
            for frame in result["frames"]:
                for side in ("native_locally_resampled", "helioviewer_download_1024"):
                    s = frame["sources"][kind][side]["bbox"][str(threshold)]
                    totals[kind]["groups"] += s["group_count"]
                    totals[kind]["extended_chains"] += s["extended_chain_groups"]
                    totals[kind]["largest"] = max(totals[kind]["largest"], s["largest_group_components"])
        print(f"gap={threshold:.3f} R☉: {totals}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
