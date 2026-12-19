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


## Individual candidate pixel-mask correspondence — 2026-12-19

The next diagnostic compared every native-resampled candidate mask directly with every Helioviewer candidate mask from the same frame. Masks are represented as inclusive row spans and intersected exactly in the common 1024×1024 output grid. This avoids inferring correspondence from bounding boxes or group centroids alone.

### Aggregate results

| Feature class | Native candidates | Helioviewer candidates | Positive-overlap edges | Greedy one-to-one pairs* | Native with overlap | Helioviewer with overlap | Native without overlap | Helioviewer without overlap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Bright off-limb | 75 | 51 | 56 | 46 | 52 | 49 | 23 | 2 |
| Dark on-disk | 5 | 6 | 6 | 5 | 5 | 6 | 0 | 0 |

*The one-to-one assignment is deterministic and prioritizes Dice overlap, then intersection size, then centroid distance. It is not a globally optimal assignment and should not be read as a validated event match.

For bright off-limb overlap edges, median IoU was 0.493 (mean 0.463; range 0.021–1.000); median Dice was 0.660. Median coverage of the smaller mask was 0.836. The greedy one-to-one pairs had median IoU 0.593. There were 49 additional native/Helioviewer pairs whose centroids were within 0.05 R☉ but whose masks did not intersect. Thus a lack of pixel overlap does not imply a lack of nearby spatial correspondence.

For dark on-disk, six positive-overlap edges were found, forming five greedy one-to-one pairs. Median IoU across edges was 0.436; median coverage of the smaller mask was 0.832. This remains a very small sample.

### IoU threshold sensitivity

Requiring a minimum IoU removes weak one-pixel or fringe intersections. Counts below are summed over the five frames; pairs are recalculated greedily after applying each edge threshold.

| Feature class | Minimum IoU | Remaining overlap edges | Greedy one-to-one pairs |
|---|---:|---:|---:|
| Bright off-limb | > 0 (any shared pixel) | 56 | 46 |
| Bright off-limb | 0.10 | 49 | 46 |
| Bright off-limb | 0.25 | 43 | 43 |
| Bright off-limb | 0.50 | 28 | 28 |
| Dark on-disk | > 0 (any shared pixel) | 6 | 5 |
| Dark on-disk | 0.10 | 6 | 5 |
| Dark on-disk | 0.25 | 3 | 3 |
| Dark on-disk | 0.50 | 3 | 3 |

The broad “any shared pixel” criterion overstates strong correspondence. For bright off-limb candidates, the greedy pair count falls from 46 to 28 at IoU ≥ 0.50. The dark sample falls from five pairs to three at IoU ≥ 0.25. These thresholds are diagnostic sensitivity points, not recommended production cutoffs.

### Observed partition disagreements

- Bright off-limb: three native candidates overlap multiple Helioviewer candidates (one in image 194961321 and two in 194968091); six Helioviewer candidates overlap multiple native candidates (one in 194951987, two in 194961321, one in 194968091, one in 194974545, and one in 194986589).
- Dark on-disk: one native candidate in image 194961321 overlaps two Helioviewer candidates.
- These are cross-product segmentation disagreements. “Split” and “merge” describe mask-overlap graph topology only; they do not mean a solar structure physically split or merged.
- 23/75 native bright candidates and 2/51 Helioviewer bright candidates had no pixel overlap with any candidate in the counterpart image product. Some no-overlap candidates nevertheless had nearby centroids.

### Per-frame counts

| Image ID | Bright native / Helioviewer | Bright overlap edges | Bright one-to-one pairs | Bright split / merge flags | Dark native / Helioviewer | Dark overlap edges |
|---:|---:|---:|---:|---:|---:|---:|
| 194951987 | 17 / 11 | 12 | 11 | 0 / 1 | 0 / 0 | 0 |
| 194961321 | 16 / 13 | 15 | 13 | 1 / 2 | 1 / 2 | 2 |
| 194968091 | 18 / 13 | 14 | 10 | 2 / 1 | 2 / 2 | 2 |
| 194974545 | 12 / 8 | 8 | 7 | 0 / 1 | 1 / 1 | 1 |
| 194986589 | 12 / 6 | 7 | 5 | 0 / 1 | 0 / 0 | 0 |

### Reproducibility and interpretation

- [Successful individual-mask diagnostic workflow](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50485710670) — all steps succeeded, including unit tests, five-frame recomputation, exact-mask group analysis, individual candidate overlap, sensitivity sweep, and artifact upload.
- [Successful full test matrix](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50485710559) — Ubuntu, Windows, and astronomy jobs all succeeded.
- Artifact: `aia304-pixel-mask-diagnostics` (ID 17309360639), containing `candidate-overlap.json`, the input candidate report, group diagnostics, sensitivity report, and resampled frame images. Retention expires 2027-01-18.

The overlap calculation uses the nominal common 1024-pixel grid and does not perform subpixel image registration. Interpolation, JPEG encoding, processing differences, and small geometric offsets can change exact mask overlap. No independent expert annotations or physical event catalogue were used as ground truth. These results therefore measure detector-output reproducibility between two image products, not solar-event detection accuracy. No production detector thresholds or event classifications were changed.


## Temporal candidate continuity screening — 2026-12-19

A further diagnostic follows candidate centroids through the five ordered snapshots already used in the cross-resolution experiment (image IDs 194951987, 194961321, 194968091, 194974545, 194986589). Native-resampled and Helioviewer detections are tracked independently. For each adjacent pair of snapshots, every candidate pair within a tested normalized-center distance is recorded as a proximity edge; a deterministic greedy nearest-distance assignment then creates one-to-one links. Tracks continue only across immediately adjacent snapshots. Unmatched candidates start new tracks; missing frames are not bridged.

The threshold sweep is 0.020, 0.040, 0.060, 0.100, and 0.150 R☉. Selected summary counts:

| Source / feature | Gate R☉ | Total tracks | Tracks in ≥2 snapshots | Tracks in ≥3 snapshots | Tracks across all 5 |
|---|---:|---:|---:|---:|---:|
| Native-resampled bright off-limb | 0.020 | 40 | 19 | 12 | 0 |
| Native-resampled bright off-limb | 0.060 | 34 | 18 | 14 | 2 |
| Native-resampled bright off-limb | 0.150 | 29 | 18 | 15 | 4 |
| Helioviewer bright off-limb | 0.020 | 30 | 14 | 6 | 0 |
| Helioviewer bright off-limb | 0.060 | 23 | 15 | 10 | 0 |
| Helioviewer bright off-limb | 0.150 | 21 | 15 | 11 | 1 |
| Native-resampled dark on-disk | 0.060 | 4 | 1 | 0 | 0 |
| Helioviewer dark on-disk | 0.060 | 5 | 1 | 0 | 0 |

For bright off-limb detections, the number of tracks persisting across at least three snapshots changes with the proximity gate. At 0.060 R☉, 14 native-resampled tracks and 10 Helioviewer tracks have at least three observations; only two native-resampled tracks span all five snapshots, and none of the Helioviewer tracks do. At the looser 0.150 R☉ gate, four and one tracks respectively span all five snapshots. The higher gate also produces many ambiguous proximity edges, so the increased persistence cannot be interpreted as stronger evidence of physical identity.

Dark on-disk detections are sparse in this five-frame sample. At the 0.060 R☉ gate, only one track in each source appears in two snapshots, and none reaches three snapshots. These counts are too small to characterize filament persistence.

### Interpretation and limitations

- This is a centroid-proximity screening experiment, not a physical feature tracker.
- No solar-rotation compensation, differential-rotation model, projection correction, temporal image registration, mask-shape motion model, or gap bridging is applied.
- The input candidate report does not include exact observation timestamps. Snapshot order is preserved, but no velocity or lifetime is calculated.
- Greedy one-to-one matching is deterministic, not globally optimal. Ambiguous multi-neighbor relations are retained separately in each transition.
- Larger gates create more candidate links and longer tracks but also more ambiguous associations. The sweep does not identify a scientifically optimal gate.
- Tracks do not prove that a prominence or filament is the same physical structure in successive images. Independent annotation and timestamp-aware solar-rotation correction are required before such claims.
- The analysis is diagnostic only; detector thresholds and production classifications are unchanged.

### Reproducibility

- [Temporal continuity diagnostic workflow — run 23](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50486322867) — all steps succeeded, including the new unit tests, recomputation of five frames, temporal continuity analysis, sensitivity sweep, and artifact upload.
- [Full test matrix — run 222](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50486322850) — Ubuntu, Windows, and Astronomy jobs all succeeded.
- Artifact: `aia304-pixel-mask-diagnostics` (ID 17309147471), including `temporal-continuity.json`; retention through 2027-01-18.


## Solar-rotation-corrected surface continuity — 2026-12-19

The temporal experiment was extended with the per-image FITS/WCS headers returned for each exact AIA 304 image ID. The observation timestamps are now read from `DATE-OBS`, rather than inferred from the image IDs or requested times:

| Image ID | FITS DATE-OBS (UTC) |
|---:|---|
| 194951987 | 2026-12-17T23:59:53.129 |
| 194961321 | 2026-12-18T06:00:05.131 |
| 194968091 | 2026-12-18T12:00:17.129 |
| 194974545 | 2026-12-18T18:00:05.129 |
| 194986589 | 2026-12-19T00:00:05.129 |

The native AIA WCS describes the 4096×4096 image. Before projecting detector candidates on the 1024×1024 comparison grid, the reference pixels and plate scale are rescaled with a pixel-center-preserving transform. The observer position is reconstructed from `DSUN_OBS` and `CRLT_OBS` (the supplied headers do not contain `HGLT_OBS`); the solar radius uses `RSUN_REF`. Candidate positions are computed from the exact mask row spans.

For dark on-disk candidates, the experiment:
1. Converts the mask centroid from the source image's helioprojective WCS to a 3D solar-surface coordinate.
2. Propagates that coordinate to the next observation using SunPy's `solar_rotate_coordinate` and its Snodgrass differential-rotation model.
3. Projects the propagated coordinate through the target image's helioprojective WCS.
4. Compares the predicted position to the target candidates, normalized by the target solar-disk radius.

The five-frame sample contains very few dark candidates: Native counts are [0, 1, 2, 1, 1], and Helioviewer counts are [0, 2, 2, 1, 1]. No surface-projection failures occurred after restricting WCS construction to coordinate keywords only.

### Rotation-corrected matching results

| Source | Gate (R☉) | One-to-one links over four transitions | Tracks in ≥2 snapshots | Tracks in ≥3 snapshots | Tracks across all 5 |
|---|---:|---:|---:|---:|---:|
| Native-resampled | 0.020 | 0 | 0 | 0 | 0 |
| Native-resampled | 0.040 | 0 | 0 | 0 | 0 |
| Native-resampled | 0.060 | 0 | 0 | 0 | 0 |
| Native-resampled | 0.100 | 1 | 1 | 0 | 0 |
| Native-resampled | 0.150 | 2 | 2 | 0 | 0 |
| Helioviewer | 0.020 | 0 | 0 | 0 | 0 |
| Helioviewer | 0.040 | 0 | 0 | 0 | 0 |
| Helioviewer | 0.060 | 0 | 0 | 0 | 0 |
| Helioviewer | 0.100 | 1 | 1 | 0 | 0 |
| Helioviewer | 0.150 | 2 | 2 | 0 | 0 |

At the 0.100 R☉ gate, the single link in both sources is between image IDs 194974545 and 194986589; rotation-corrected separations are 0.06266 R☉ (Native) and 0.06339 R☉ (Helioviewer). At 0.150 R☉, an additional link appears between 194961321 and 194968091, with separations 0.14661 R☉ and 0.14569 R☉ respectively. No candidate track spans three snapshots.

For comparison, the earlier uncorrected image-plane centroid experiment at 0.060 R☉ produced one two-snapshot dark-candidate track in each source. With solar rotation and WCS projection applied, that link disappears at 0.060 R☉. This is a useful warning: apparent proximity in image coordinates can create a correspondence that is not supported after accounting for solar rotation.

### Interpretation limits

- This five-frame set has only five Native and six Helioviewer dark candidates in total, so the result is statistically sparse.
- No tracks persist through three snapshots, even at the loosest tested gate. This does **not** prove that no physical filament persisted; the detector may miss, split, merge, or shift the same structure between frames.
- The 0.150 R☉ gate is permissive: the additional 194961321→194968091 links are near its upper limit and are weak candidate correspondences, not confirmed identities.
- Surface propagation assumes that the mask centroid lies on the solar surface. AIA 304 structures may extend above it; the assumption is approximate even for on-disk features.
- The Snodgrass law is a differential-rotation model, not a measured velocity for each feature. No magnetic connectivity, feature deformation model, or gap bridging is used.
- Off-limb bright candidates remain on the separate image-plane diagnostic; they are not propagated as surface points because their heights are unknown.
- The results are continuity-screening diagnostics, not physical event labels or ground truth.

### Reproducibility

- [AIA 304 pixel-mask diagnostics — run 2dbdd46](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50489006803) — all steps succeeded, including WCS-based rotation-corrected temporal analysis and artifact upload.
- [Full test matrix — run 2dbdd46](https://github.com/mikenilsonforeva-ux/solar-wind/actions/runs/50489006840) — Ubuntu, Windows, and Astronomy jobs all succeeded.
- Artifact: `aia304-pixel-mask-diagnostics` (ID 17309882428), containing `temporal-continuity.json`; retained through 2027-01-18.
