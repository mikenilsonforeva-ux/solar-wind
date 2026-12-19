# AIA 304 native-resolution validation review

## Scope

Five Helioviewer SDO/AIA 304 Å frames were processed at 4096 × 4096 and compared with the earlier 1024 × 1024 validation set. The image IDs match across both sets, so the comparison uses the same nearest Helioviewer observations.

This is a detector-behavior comparison, not a detection-accuracy evaluation. There are no independent labels or confirmed-event annotations.

## Observed counts

| Image ID | Bright candidates at 1024 | Bright candidates at 4096 | Dark candidates at 4096 |
| --- | ---: | ---: | ---: |
| 194951987 | 11 | 356 | 6 |
| 194961321 | 13 | 262 | 5 |
| 194968091 | 13 | 250 | 8 |
| 194974545 | 8 | 298 | 4 |
| 194986589 | 6 | 232 | 1 |

The native-resolution set contains 1,398 bright and 24 dark candidates. The number of bright components rises substantially at 4096 pixels. This confirms that the current detector is resolution-dependent; it does not establish that the additional components are solar structures.

## Scale-normalized size comparison

The detector now records candidate pixel area as a fraction of the apparent solar-disk area, plus bounding-box dimensions in solar-radius units. This allows later comparisons without treating a pixel as the same physical/angular scale at every image size.

In the existing reports, median bright-component area fractions at native resolution are approximately 0.96–1.21 × 10^-6 of the disk area. At 1024 pixels, the corresponding medians are approximately 1.81–5.54 × 10^-6. Thus, native-resolution detections include many substantially smaller components even after normalizing by disk radius.

## Interpretation and constraints

- Do not interpret candidate counts or temporal tracks as event counts.
- Do not interpret the confidence field as a probability.
- Do not raise intensity thresholds merely to suppress the larger native-resolution candidate count.
- Do not change the default minimum-component threshold until a controlled resolution-invariance experiment is completed.
- The current 1024 and 4096 downloads may differ in server-side resampling and JPEG encoding. The difference cannot be attributed solely to physical resolution from these reports.

## Next validation steps

1. Re-run the native-resolution validator after the paginated detail-montage fix. The montage is split into pages of at most 1,200 tiles, avoiding Qt's 65,500-pixel image-dimension limit.
2. Review representative small and large candidates on the original frames.
3. Build a controlled comparison by locally resampling each native frame to 1024 pixels with a documented interpolation method, then compare detections against the Helioviewer 1024 download.
4. Only after that comparison, decide whether minimum component area should be specified in solar-radius-normalized units or whether the detector should use a single standardized image scale.

## Status

Experimental screening only. No prominence or filament detections are confirmed by this analysis.

## Controlled 4096 → 1024 resampling comparison

The controlled comparison tool was run locally against the five matching image IDs. It downsamples each native 4096 × 4096 PNG with Qt `SmoothTransformation`, then compares that result with the separate 1024 × 1024 Helioviewer download. The earlier 1024 report did not retain the original PNGs, so the tool re-fetched those frames from Helioviewer and verified each returned image ID against the report before comparison.

| Image ID | Local-resample bright | Helioviewer-1024 bright | Local-resample dark | Helioviewer-1024 dark | Grayscale MAE (0–255) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 194951987 | 17 | 11 | 0 | 2 | 3.258 |
| 194961321 | 16 | 13 | 2 | 1 | 3.262 |
| 194968091 | 18 | 13 | 0 | 2 | 3.248 |
| 194974545 | 12 | 8 | 2 | 1 | 3.254 |
| 194986589 | 12 | 6 | 1 | 1 | 3.242 |
| **Total** | **75** | **51** | **5** | **7** | **3.253 mean** |

The mean absolute grayscale difference is about 3.253 intensity levels out of 255 (about 1.28% of the full 8-bit range). Despite this modest average pixel difference, the detector produces different component counts: local resampling yields 75 bright and 5 dark candidates, versus 51 bright and 7 dark candidates from the Helioviewer 1024 frames. The detector is therefore sensitive to image-generation/resampling differences near its segmentation thresholds.

This experiment does **not** prove which 1024 image is more faithful to the native data. The discrepancy may include interpolation kernel, registration, JPEG encoding, and server-side image processing. It also does not provide ground truth for candidate validity. Keep thresholds unchanged; next inspect the per-frame difference maps and candidate-level correspondence before considering a standardized preprocessing path.

The local run completed successfully with exit code 0 and wrote `artifacts/aia304-resampling-comparison/report.json`. Its generated comparison artifacts remain local until explicitly committed to the review branch.
