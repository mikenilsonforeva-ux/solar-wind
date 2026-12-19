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
