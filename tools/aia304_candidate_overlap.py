"""Compare individual AIA 304 candidates by exact mask overlap across image products.

Masks are encoded as inclusive [row, x_start, x_end] spans in the common
1024-pixel output grid. Results are geometric correspondences, not event labels.
"""
from __future__ import annotations

import argparse
import json
from math import hypot
from pathlib import Path


def _row_intervals(candidate: dict) -> dict[int, list[tuple[int, int]]]:
    rows: dict[int, list[tuple[int, int]]] = {}
    for span in candidate["mask_row_spans"]:
        if len(span) != 3:
            raise ValueError("mask spans must be [row, x_start, x_end]")
        y, x0, x1 = map(int, span)
        if x0 > x1:
            raise ValueError("mask span start must not exceed end")
        rows.setdefault(y, []).append((x0, x1))
    return rows


def mask_overlap(left: dict, right: dict) -> dict:
    """Return exact intersection and overlap metrics for two inclusive row-span masks."""
    if "mask_row_spans" not in left or "mask_row_spans" not in right:
        raise ValueError("candidate report does not contain pixel masks")
    a, b = _row_intervals(left), _row_intervals(right)
    area_a = sum(x1 - x0 + 1 for spans in a.values() for x0, x1 in spans)
    area_b = sum(x1 - x0 + 1 for spans in b.values() for x0, x1 in spans)
    intersection = 0
    for y in a.keys() & b.keys():
        left_spans = sorted(a[y])
        right_spans = sorted(b[y])
        i = j = 0
        while i < len(left_spans) and j < len(right_spans):
            ax0, ax1 = left_spans[i]
            bx0, bx1 = right_spans[j]
            intersection += max(0, min(ax1, bx1) - max(ax0, bx0) + 1)
            if ax1 < bx1:
                i += 1
            else:
                j += 1
    union = area_a + area_b - intersection
    smaller = min(area_a, area_b)
    return {
        "left_pixels_from_spans": area_a,
        "right_pixels_from_spans": area_b,
        "intersection_pixels": intersection,
        "union_pixels": union,
        "iou": intersection / union if union else 0.0,
        "dice": 2 * intersection / (area_a + area_b) if area_a + area_b else 0.0,
        "smaller_mask_coverage": intersection / smaller if smaller else 0.0,
    }


def _threshold_sensitivity(edges: list[dict], thresholds=(0.1, 0.25, 0.5)) -> dict:
    """Recompute deterministic one-to-one pairing after minimum-IoU filtering."""
    result = {}
    for threshold in thresholds:
        eligible = [edge for edge in edges if edge["iou"] >= threshold]
        ordered = sorted(eligible, key=lambda e: (
            -e["dice"], -e["intersection_pixels"], e["centroid_distance_rsun"],
            e["native_candidate_index"], e["helioviewer_candidate_index"],
        ))
        used_left: set[int] = set()
        used_right: set[int] = set()
        pairs = 0
        for edge in ordered:
            i = edge["native_candidate_index"]
            j = edge["helioviewer_candidate_index"]
            if i not in used_left and j not in used_right:
                used_left.add(i)
                used_right.add(j)
                pairs += 1
        result[f"{threshold:.2f}"] = {
            "minimum_iou": threshold,
            "overlap_edges": len(eligible),
            "one_to_one_pairs": pairs,
        }
    return result


def compare_candidates(left: list[dict], right: list[dict],
                       max_centroid_distance_rsun: float = 0.05) -> dict:
    """Build overlap links, split/merge diagnostics, and a greedy one-to-one pairing."""
    if max_centroid_distance_rsun < 0:
        raise ValueError("max_centroid_distance_rsun must be non-negative")
    edges = []
    nearby_nonoverlap = []
    left_degree = [0] * len(left)
    right_degree = [0] * len(right)
    nearest_left = [None] * len(left)
    nearest_right = [None] * len(right)

    for i, a in enumerate(left):
        for j, b in enumerate(right):
            distance = hypot(
                a["center_dx_rsun"] - b["center_dx_rsun"],
                a["center_dy_rsun"] - b["center_dy_rsun"],
            )
            overlap = mask_overlap(a, b)
            if nearest_left[i] is None or distance < nearest_left[i]["distance_rsun"]:
                nearest_left[i] = {"candidate_index": j, "distance_rsun": distance,
                                   "intersection_pixels": overlap["intersection_pixels"]}
            if nearest_right[j] is None or distance < nearest_right[j]["distance_rsun"]:
                nearest_right[j] = {"candidate_index": i, "distance_rsun": distance,
                                    "intersection_pixels": overlap["intersection_pixels"]}
            if overlap["intersection_pixels"]:
                left_degree[i] += 1
                right_degree[j] += 1
                edges.append({
                    "native_candidate_index": i,
                    "helioviewer_candidate_index": j,
                    "centroid_distance_rsun": distance,
                    **overlap,
                })
            elif distance <= max_centroid_distance_rsun:
                nearby_nonoverlap.append({
                    "native_candidate_index": i,
                    "helioviewer_candidate_index": j,
                    "centroid_distance_rsun": distance,
                })

    # Greedy assignment prioritizes mask Dice, then intersection, then proximity.
    ordered = sorted(edges, key=lambda e: (
        -e["dice"], -e["intersection_pixels"], e["centroid_distance_rsun"],
        e["native_candidate_index"], e["helioviewer_candidate_index"],
    ))
    used_left: set[int] = set()
    used_right: set[int] = set()
    pairs = []
    for edge in ordered:
        i, j = edge["native_candidate_index"], edge["helioviewer_candidate_index"]
        if i in used_left or j in used_right:
            continue
        used_left.add(i)
        used_right.add(j)
        pairs.append(edge)

    split_candidates = [
        {"native_candidate_index": i, "overlapping_helioviewer_indices":
         [e["helioviewer_candidate_index"] for e in edges if e["native_candidate_index"] == i]}
        for i, degree in enumerate(left_degree) if degree > 1
    ]
    merge_candidates = [
        {"helioviewer_candidate_index": j, "overlapping_native_indices":
         [e["native_candidate_index"] for e in edges if e["helioviewer_candidate_index"] == j]}
        for j, degree in enumerate(right_degree) if degree > 1
    ]
    return {
        "native_candidates": len(left),
        "helioviewer_candidates": len(right),
        "overlap_edges": len(edges),
        "one_to_one_matches": len(pairs),
        "native_with_any_overlap": sum(d > 0 for d in left_degree),
        "helioviewer_with_any_overlap": sum(d > 0 for d in right_degree),
        "native_without_overlap": [i for i, d in enumerate(left_degree) if d == 0],
        "helioviewer_without_overlap": [j for j, d in enumerate(right_degree) if d == 0],
        "native_split_candidates": split_candidates,
        "helioviewer_merge_candidates": merge_candidates,
        "one_to_one_pairs": pairs,
        "all_overlap_edges": edges,
        "iou_threshold_sensitivity": _threshold_sensitivity(edges),
        "nearby_nonoverlap_pairs": nearby_nonoverlap,
        "nearest_centroid_without_overlap_filter": {
            "native_to_helioviewer": nearest_left,
            "helioviewer_to_native": nearest_right,
        },
        "limitations": [
            "Masks are compared in the shared 1024-pixel coordinate grid without subpixel registration.",
            "Positive pixel overlap is a geometric relation, not proof of physical event identity.",
            "Split/merge flags depend on any shared pixel and do not establish causal splitting or merging.",
            "Greedy Dice-prioritized pairing is deterministic but not globally optimal.",
            "No-overlap candidates can still be nearby; nearest-centroid diagnostics are retained separately.",
        ],
    }


def analyze(report: dict, max_centroid_distance_rsun: float = 0.05) -> dict:
    frames = []
    for frame in report["frames"]:
        features = {}
        for kind in ("bright_off_limb", "dark_on_disk"):
            native = frame["detector"]["native_locally_resampled"]["candidates"][kind]
            helioviewer = frame["detector"]["helioviewer_download_1024"]["candidates"][kind]
            features[kind] = compare_candidates(native, helioviewer, max_centroid_distance_rsun)
        frames.append({"image_id": frame["image_id"], "features": features})
    totals = {}
    for kind in ("bright_off_limb", "dark_on_disk"):
        totals[kind] = {
            key: sum(frame["features"][kind][key] for frame in frames)
            for key in ("native_candidates", "helioviewer_candidates", "overlap_edges",
                        "one_to_one_matches", "native_with_any_overlap",
                        "helioviewer_with_any_overlap")
        }
        totals[kind]["native_without_overlap"] = sum(
            len(frame["features"][kind]["native_without_overlap"]) for frame in frames)
        totals[kind]["helioviewer_without_overlap"] = sum(
            len(frame["features"][kind]["helioviewer_without_overlap"]) for frame in frames)
        totals[kind]["native_split_candidates"] = sum(
            len(frame["features"][kind]["native_split_candidates"]) for frame in frames)
        totals[kind]["helioviewer_merge_candidates"] = sum(
            len(frame["features"][kind]["helioviewer_merge_candidates"]) for frame in frames)
        totals[kind]["iou_threshold_sensitivity"] = {
            threshold: {
                "minimum_iou": float(threshold),
                "overlap_edges": sum(
                    frame["features"][kind]["iou_threshold_sensitivity"][threshold]["overlap_edges"]
                    for frame in frames),
                "one_to_one_pairs": sum(
                    frame["features"][kind]["iou_threshold_sensitivity"][threshold]["one_to_one_pairs"]
                    for frame in frames),
            }
            for threshold in ("0.10", "0.25", "0.50")
        }
    return {
        "method": "exact inclusive pixel-mask overlap in the common 1024x1024 grid",
        "max_centroid_distance_rsun_for_context": max_centroid_distance_rsun,
        "image_ids": report.get("image_ids", []),
        "totals": totals,
        "frames": frames,
        "limitations": [
            "Native and Helioviewer images share a nominal pixel grid but may have subpixel registration differences.",
            "Overlap correspondence is not a validated physical event association or a ground-truth label.",
            "Candidate indices are local to each source and frame.",
            "This is an experimental diagnostic; production detector thresholds and classifications are unchanged.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--max-centroid-distance-rsun", type=float, default=0.05)
    parser.add_argument("--output", type=Path, default=Path("aia304-candidate-overlap.json"))
    args = parser.parse_args()
    if args.max_centroid_distance_rsun < 0:
        parser.error("centroid distance must be non-negative")
    result = analyze(json.loads(args.report.read_text(encoding="utf-8")),
                     args.max_centroid_distance_rsun)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Отчёт перекрытия кандидатов: {args.output}")
    for kind, values in result["totals"].items():
        print(f"{kind}: {values}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
