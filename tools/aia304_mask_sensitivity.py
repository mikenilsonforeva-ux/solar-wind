"""Sweep AIA 304 exact-mask grouping and cross-resolution matching tolerances."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from .aia304_mask_stability import analyze, group_mask_candidates
except ImportError:  # Direct execution
    from aia304_mask_stability import analyze, group_mask_candidates


def adjusted_rand_index(left: list[list[int]], right: list[list[int]]) -> float | None:
    """Adjusted Rand index for two partitions of the same indexed components."""
    from math import comb

    left_flat = sorted(index for group in left for index in group)
    right_flat = sorted(index for group in right for index in group)
    if left_flat != right_flat:
        raise ValueError("partitions must contain the same component indices")
    n = len(left_flat)
    if n < 2:
        return None

    contingency: dict[tuple[int, int], int] = {}
    left_sizes = [len(group) for group in left]
    right_sizes = [len(group) for group in right]
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            overlap = len(set(a).intersection(b))
            if overlap:
                contingency[(i, j)] = overlap
    sum_cells = sum(comb(value, 2) for value in contingency.values())
    sum_left = sum(comb(value, 2) for value in left_sizes)
    sum_right = sum(comb(value, 2) for value in right_sizes)
    total = comb(n, 2)
    expected = sum_left * sum_right / total
    maximum = (sum_left + sum_right) / 2
    if maximum == expected:
        return 1.0
    return (sum_cells - expected) / (maximum - expected)


def _partition_sensitivity(report: dict, gaps: list[float]) -> dict:
    output = []
    for kind in ("bright_off_limb", "dark_on_disk"):
        for side, geometry_key, source_label in (
            ("native_locally_resampled", "native_resampled", "native"),
            ("helioviewer_download_1024", "helioviewer_1024", "helioviewer"),
        ):
            for frame in report["frames"]:
                candidates = frame["detector"][side]["candidates"][kind]
                radius = frame["geometry"][geometry_key]["radius"]
                partitions = {
                    gap: [
                        group["candidate_indices"]
                        for group in group_mask_candidates(candidates, gap, radius)
                    ]
                    for gap in gaps
                }
                for index, left_gap in enumerate(gaps):
                    for right_gap in gaps[index + 1:]:
                        output.append({
                            "feature": kind,
                            "source": source_label,
                            "image_id": frame["image_id"],
                            "gap_a_rsun": left_gap,
                            "gap_b_rsun": right_gap,
                            "candidate_count": len(candidates),
                            "adjusted_rand_index": adjusted_rand_index(
                                partitions[left_gap], partitions[right_gap]
                            ),
                        })
    summaries = []
    for kind in ("bright_off_limb", "dark_on_disk"):
        for source in ("native", "helioviewer"):
            values = [
                item["adjusted_rand_index"] for item in output
                if item["feature"] == kind and item["source"] == source
                and item["adjusted_rand_index"] is not None
            ]
            summaries.append({
                "feature": kind, "source": source,
                "pairwise_frame_comparisons": len(values),
                "mean_adjusted_rand_index": sum(values) / len(values) if values else None,
                "minimum_adjusted_rand_index": min(values) if values else None,
            })
    return {"method": "adjusted Rand index of candidate-component partitions across gap thresholds",
            "comparisons": output, "summary": summaries}


def summarize_sweep(report: dict, gap_thresholds: list[float],
                    match_distances: list[float]) -> dict:
    if not gap_thresholds or not match_distances:
        raise ValueError("both threshold lists must be non-empty")
    if any(value < 0 for value in gap_thresholds + match_distances):
        raise ValueError("thresholds must be non-negative")
    results = []
    for gap in gap_thresholds:
        for distance in match_distances:
            analysis = analyze(report, gap, distance)
            features = {}
            for kind in ("bright_off_limb", "dark_on_disk"):
                native_groups = hv_groups = matches = 0
                native_unmatched = hv_unmatched = 0
                distances = []
                frames_with_match = 0
                for frame in analysis["frames"]:
                    values = frame["features"][kind]
                    pair = values["matches"]
                    native_groups += values["native_mask_groups"]
                    hv_groups += values["helioviewer_mask_groups"]
                    matches += pair["matches"]
                    native_unmatched += pair["native_unmatched"]
                    hv_unmatched += pair["helioviewer_unmatched"]
                    distances.extend(item["center_distance_rsun"] for item in pair["pairs"])
                    frames_with_match += pair["matches"] > 0
                features[kind] = {
                    "native_groups": native_groups,
                    "helioviewer_groups": hv_groups,
                    "matched_groups": matches,
                    "native_unmatched": native_unmatched,
                    "helioviewer_unmatched": hv_unmatched,
                    "native_match_fraction": matches / native_groups if native_groups else None,
                    "helioviewer_match_fraction": matches / hv_groups if hv_groups else None,
                    "frames_with_at_least_one_match": frames_with_match,
                    "median_center_distance_rsun": (
                        sorted(distances)[(len(distances) - 1) // 2] if distances else None
                    ),
                }
            results.append({
                "gap_threshold_rsun": gap,
                "match_distance_rsun": distance,
                "features": features,
            })
    partition_stability = _partition_sensitivity(report, gap_thresholds)
    baseline = next(
        (item for item in results
         if item["gap_threshold_rsun"] == 0.015 and item["match_distance_rsun"] == 0.03),
        None,
    )
    if baseline:
        for item in results:
            item["delta_from_baseline"] = {}
            for kind in ("bright_off_limb", "dark_on_disk"):
                current = item["features"][kind]
                reference = baseline["features"][kind]
                item["delta_from_baseline"][kind] = {
                    "matched_groups": current["matched_groups"] - reference["matched_groups"],
                    "native_groups": current["native_groups"] - reference["native_groups"],
                    "helioviewer_groups": current["helioviewer_groups"] - reference["helioviewer_groups"],
                }
    return {
        "method": "independent parameter sweep; exact pixel-mask single-linkage grouping; greedy one-to-one center matching",
        "gap_thresholds_rsun": gap_thresholds,
        "match_distances_rsun": match_distances,
        "baseline": {"gap_threshold_rsun": 0.015, "match_distance_rsun": 0.03},
        "baseline_included": baseline is not None,
        "results": results,
        "partition_stability": partition_stability,
        "limitations": [
            "Parameter stability is not physical validation or a probability of event identity.",
            "Greedy nearest-center matching is deterministic but not globally optimal.",
            "The two image products may differ in encoding, resampling, registration, and processing.",
            "The sweep is diagnostic only and does not tune or change production detector thresholds.",
        ],
    }


def _values(raw: str) -> list[float]:
    return [float(part.strip()) for part in raw.split(",") if part.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--gap-thresholds", default="0.005,0.01,0.015,0.02,0.03")
    parser.add_argument("--match-distances", default="0.01,0.02,0.03,0.05")
    parser.add_argument("--output", type=Path, default=Path("aia304-mask-sensitivity.json"))
    args = parser.parse_args()
    try:
        result = summarize_sweep(
            json.loads(args.report.read_text(encoding="utf-8")),
            _values(args.gap_thresholds), _values(args.match_distances),
        )
    except ValueError as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Отчёт чувствительности: {args.output}")
    for item in result["results"]:
        bright = item["features"]["bright_off_limb"]
        dark = item["features"]["dark_on_disk"]
        print(f"gap={item['gap_threshold_rsun']:.3f}, match={item['match_distance_rsun']:.3f}: "
              f"bright={bright['matched_groups']}/{bright['native_groups']} native, "
              f"{bright['matched_groups']}/{bright['helioviewer_groups']} HV; "
              f"dark={dark['matched_groups']}/{dark['native_groups']} native, "
              f"{dark['matched_groups']}/{dark['helioviewer_groups']} HV")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
