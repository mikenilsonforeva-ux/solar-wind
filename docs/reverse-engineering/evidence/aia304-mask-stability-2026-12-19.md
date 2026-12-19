# AIA 304 exact-mask cross-resolution stability — 2026-12-19

## Scope

Five identical Helioviewer image IDs were evaluated in two 1024×1024 products:

- the 4096×4096 native image locally downsampled with Qt `SmoothTransformation`;
- the separately downloaded Helioviewer 1024 image.

Both were processed with the same detector implementation and shared experimental thresholds (bright 144.5; dark 214.7321). Exact candidate pixel masks were grouped using a mask-to-mask Euclidean gap of 0.015 solar radii. Resulting groups were matched one-to-one by normalized center, with a maximum center separation of 0.03 solar radii.

## Results

| Feature class | Native components / groups | Helioviewer components / groups | Matched groups | Native unmatched | Helioviewer unmatched |
|---|---:|---:|---:|---:|---:|
| Bright off-limb | 75 / 44 | 51 / 39 | 34 | 10 | 5 |
| Dark on-disk | 5 / 5 | 6 / 5 | 5 | 0 | 0 |

For bright off-limb groups, 34/44 (77.3%) of native groups and 34/39 (87.2%) of Helioviewer groups were matched. Median matched-center separation was 0.00444 R☉; maximum was 0.02524 R☉.

For dark on-disk groups, all five non-empty groups were matched. The first frame had no dark candidates in either product. Median matched-center separation was 0.00174 R☉; maximum was 0.00615 R☉.

Per-frame bright group matches:

| Helioviewer image ID | Native groups | Helioviewer groups | Matches | Native unmatched | Helioviewer unmatched |
|---:|---:|---:|---:|---:|---:|
| 194951987 | 13 | 9 | 8 | 5 | 1 |
| 194961321 | 9 | 7 | 7 | 2 | 0 |
| 194968091 | 9 | 9 | 8 | 1 | 1 |
| 194974545 | 9 | 8 | 7 | 2 | 1 |
| 194986589 | 4 | 6 | 4 | 0 | 2 |

## Interpretation and limitations

- Bright off-limb group structure is only partly stable across the two image products. A majority of groups have a spatial counterpart, but unmatched groups and differences in component counts remain substantial.
- Dark on-disk groups are spatially consistent in this five-frame sample, but the sample is small and includes only five non-empty groups.
- These are spatial correspondences, not verified physical event identities, prominence/filament truth labels, or evidence of magnetic connectivity.
- Matching uses greedy nearest-center assignment with a hard distance cap; it is transparent and deterministic, but not a globally optimal assignment.
- The two 1024 products can differ through interpolation, JPEG encoding, registration, and image processing. This experiment does not isolate those effects.
- No detector implementation, production threshold, or event classification was changed.

## Reproduction

The GitHub Actions run recomputes candidate masks, performs bbox/pixel-mask diagnostics, produces this cross-resolution stability JSON, and uploads all outputs as the `aia304-pixel-mask-diagnostics` artifact (30-day retention).

- [Successful diagnostic workflow run](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50484827070)
- [Successful full test workflow run](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50484827048)


## Sensitivity sweep — 2026-12-19

A 5×4 sweep varied the mask grouping gap (0.005, 0.010, 0.015, 0.020, 0.030 R☉) and center-match cap (0.010, 0.020, 0.030, 0.050 R☉). The sweep reran grouping and one-to-one matching independently for each parameter pair.

Bright off-limb results (matched groups; group totals shown as native / Helioviewer):

| Mask gap R☉ | Match cap 0.010 | 0.020 | 0.030 | 0.050 |
|---:|---:|---:|---:|---:|
| 0.005 | 38 (66 / 49) | 45 (66 / 49) | 46 (66 / 49) | 46 (66 / 49) |
| 0.010 | 33 (52 / 41) | 37 (52 / 41) | 37 (52 / 41) | 38 (52 / 41) |
| 0.015 | 28 (44 / 39) | 33 (44 / 39) | 34 (44 / 39) | 34 (44 / 39) |
| 0.020 | 18 (36 / 35) | 24 (36 / 35) | 25 (36 / 35) | 28 (36 / 35) |
| 0.030 | 17 (30 / 31) | 20 (30 / 31) | 22 (30 / 31) | 25 (30 / 31) |

At the baseline (gap 0.015, match cap 0.030), 34 of 44 native groups and 34 of 39 Helioviewer groups match. Tightening only the match cap to 0.010 lowers the count to 28; loosening it to 0.050 leaves the count at 34. Changing the grouping gap has a larger effect on the number and composition of groups: native group totals range from 30 to 66, Helioviewer totals from 31 to 49.

Dark on-disk results are invariant over this grid: five groups on each side and five matches for every tested parameter pair. This is a small sample (five non-empty groups), not a broad validation.

### Interpretation

- The existence of a majority of spatial correspondences among bright off-limb groups persists across much of the tested grid, but the exact count is parameter-dependent.
- The apparent best match count is not a reason to select the loosest grouping or matching parameters: larger grouping gaps merge components and larger match caps accept more distant centers.
- The baseline remains a documented reference point, not an optimized or scientifically validated setting.
- The next validation should compare actual member candidate identities across parameter settings and evaluate against independently annotated solar structures. Aggregate match counts alone cannot establish identity or correctness.

### CI for the sensitivity sweep

- [AIA 304 diagnostics, including sweep and artifact upload](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50485127709) — success.
- [Full Ubuntu, Windows, and astronomy test matrix](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50485127733) — all three jobs success.
- Artifact: `aia304-pixel-mask-diagnostics`, containing `mask-sensitivity.json`, `mask-stability.json`, `chain-diagnostics.json`, `report.json`, and the resampled frames. Retention: 30 days.


## Component-partition stability

The sensitivity tool now preserves each group's original candidate indices and calculates the adjusted Rand index (ARI) between the component partitions produced at every pair of grouping gaps. ARI compares the same candidate set and is independent of the cross-resolution center-match cap.

| Feature class | Source | Defined frame-pair comparisons | Mean ARI | Minimum ARI |
|---|---|---:|---:|---:|
| Bright off-limb | Native-resampled | 50 | 0.476 | 0.000 |
| Bright off-limb | Helioviewer | 50 | 0.544 | 0.000 |
| Dark on-disk | Native-resampled | 10 | 1.000 | 1.000 |
| Dark on-disk | Helioviewer | 20 | 1.000 | 1.000 |

ARI is undefined for frames with fewer than two candidates; those cases are excluded from the summary. Dark-region partitions that can be compared are identical across the tested gap thresholds. Bright-region partitions are appreciably more sensitive: the mean ARI is about 0.48–0.54, with some frame/threshold pairs showing no adjusted agreement beyond chance.

This adds a stronger result than aggregate group counts: the bright off-limb candidate grouping itself is not highly invariant to the chosen gap threshold. The dark result is encouraging but based on few non-empty components. Neither result validates physical event identity.

The per-group records in `mask-stability.json` now retain native and Helioviewer candidate indices for every matched pair, allowing later inspection of exactly which components were merged or split.
