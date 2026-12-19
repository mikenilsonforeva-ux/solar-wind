"""Compare Helioviewer 1024px downloads with local downsampling of native frames.

This isolates one part of the resolution experiment: both detector runs use the
same detector implementation, while one image is a local Qt resample of the
4096px frame and the other is the separately downloaded 1024px frame.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from math import sqrt
from pathlib import Path

from solar_wind.analysis.aia_features import detect_aia304_candidates
from solar_wind.analysis.solar_geometry import (
    SolarDiskGeometry,
    scale_solar_disk_geometry,
)


def _gray_bytes(image) -> bytes:
    from PySide6.QtGui import QImage

    gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
    stride = gray.bytesPerLine()
    raw = bytes(gray.constBits())
    return b"".join(
        raw[row * stride:row * stride + gray.width()]
        for row in range(gray.height())
    )


def image_difference_stats(left: bytes, right: bytes) -> dict:
    if len(left) != len(right) or not left:
        raise ValueError("Изображения должны иметь одинаковый ненулевой размер.")
    differences = [abs(a - b) for a, b in zip(left, right)]
    ordered = sorted(differences)
    count = len(ordered)
    return {
        "mae": sum(ordered) / count,
        "rmse": sqrt(sum(value * value for value in ordered) / count),
        "p95_absolute_difference": ordered[min(count - 1, int(0.95 * count))],
        "max_absolute_difference": ordered[-1],
        "identical_pixel_fraction": sum(value == 0 for value in differences) / count,
    }


def _geometry(record: dict) -> SolarDiskGeometry:
    value = record["disk_geometry"]
    return SolarDiskGeometry(
        center_x=float(value["center_x"]),
        center_y=float(value["center_y"]),
        radius=float(value["radius"]),
        source=str(value.get("source", "validation report")),
    )


def _candidate_summary(result, solar_radius_pixels: float) -> dict:
    def summarize(items):
        return {
            "count": len(items),
            "median_pixels": (
                sorted(item.pixels for item in items)[len(items) // 2]
                if items else None
            ),
            "median_bbox_width_rsun": (
                sorted(item.width / solar_radius_pixels for item in items)[len(items) // 2]
                if items else None
            ),
            "median_bbox_height_rsun": (
                sorted(item.height / solar_radius_pixels for item in items)[len(items) // 2]
                if items else None
            ),
        }

    return {
        "bright_off_limb": summarize(result.prominences),
        "dark_on_disk": summarize(result.filaments),
        "bright_threshold": result.bright_threshold,
        "dark_threshold": result.dark_threshold,
    }


def _mask_row_spans(item, image_width: int) -> list[list[int]]:
    """Compact exact component mask as inclusive [y, x_start, x_end] runs."""
    rows: dict[int, list[int]] = {}
    for index in item.pixel_indices:
        y, x = divmod(index, image_width)
        rows.setdefault(y, []).append(x)
    spans: list[list[int]] = []
    for y, xs in sorted(rows.items()):
        xs.sort()
        start = previous = xs[0]
        for x in xs[1:]:
            if x > previous + 1:
                spans.append([y, start, previous])
                start = x
            previous = x
        spans.append([y, start, previous])
    return spans


def _candidate_records(items, geometry: SolarDiskGeometry, image_width: int = 1024) -> list[dict]:
    """Serialize candidate geometry in pixels and solar-radius-normalized units."""
    records = []
    for item in items:
        center_x = item.x + (item.width - 1) / 2
        center_y = item.y + (item.height - 1) / 2
        records.append({
            "kind": item.kind,
            "x": item.x,
            "y": item.y,
            "width": item.width,
            "height": item.height,
            "pixels": item.pixels,
            "confidence": item.confidence,
            "center_x": center_x,
            "center_y": center_y,
            "center_dx_rsun": (center_x - geometry.center_x) / geometry.radius,
            "center_dy_rsun": (center_y - geometry.center_y) / geometry.radius,
            "bbox_width_rsun": item.width / geometry.radius,
            "bbox_height_rsun": item.height / geometry.radius,
            "area_fraction_of_disk": item.pixels / (3.141592653589793 * geometry.radius ** 2),
            "mask_row_spans": _mask_row_spans(item, image_width),
        })
    return records


def _load_low_image(low_path: Path, low_record: dict, target_width: int):
    """Load a committed low-resolution PNG or retrieve the exact Helioviewer frame.

    Earlier review artifacts kept only candidate overlays, not original PNGs.
    In that case, re-fetch by the report timestamp and verify the image ID.
    """
    from PySide6.QtGui import QImage

    if low_path.is_file():
        return QImage(str(low_path)), "local_png"

    from solar_wind.data.providers.helioviewer import fetch_aia304_image

    requested_at = datetime.fromisoformat(low_record["requested_at"])
    downloaded = fetch_aia304_image(
        requested_at=requested_at, image_width=target_width
    )
    if downloaded.image_id != low_record["image_id"]:
        raise ValueError(
            "Helioviewer вернул другой image ID для отсутствующего кадра: "
            f"ожидался {low_record['image_id']}, получен {downloaded.image_id}."
        )
    image = QImage.fromData(downloaded.image, "JPG")
    return image, "downloaded_from_helioviewer"


def compare_frame(
    native_dir: Path,
    low_dir: Path,
    output_dir: Path,
    native_record: dict,
    low_record: dict,
    target_width: int,
    bright_threshold_override: float | None = None,
    dark_threshold_override: float | None = None,
) -> dict:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    image_id = native_record["image_id"]
    if image_id != low_record["image_id"]:
        raise ValueError(f"Image ID mismatch: {image_id} != {low_record['image_id']}")

    native_name = native_record["files"]["original_png"]
    low_name = low_record["files"]["original_png"]
    native = QImage(str(native_dir / native_name))
    low, low_image_source = _load_low_image(
        low_dir / low_name, low_record, target_width
    )
    if native.isNull() or low.isNull():
        raise ValueError(f"Не удалось открыть кадр image ID {image_id}.")
    if native.width() != native.height():
        raise ValueError("Ожидался квадратный native-кадр.")
    if low.width() != target_width or low.height() != target_width:
        raise ValueError(
            f"Кадр {image_id}: ожидался размер {target_width}x{target_width}, "
            f"получен {low.width()}x{low.height()}."
        )
    if native.width() <= target_width:
        raise ValueError("Native-кадр должен быть больше целевого размера.")

    locally_resampled = native.scaled(
        target_width,
        target_width,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    native_geometry = scale_solar_disk_geometry(
        _geometry(native_record),
        source_width=native.width(),
        source_height=native.height(),
        target_width=target_width,
        target_height=target_width,
    )
    low_geometry = _geometry(low_record)

    native_pixels = _gray_bytes(locally_resampled)
    low_pixels = _gray_bytes(low)
    native_result = detect_aia304_candidates(
        native_pixels, target_width, target_width,
        center_x=native_geometry.center_x,
        center_y=native_geometry.center_y,
        radius=native_geometry.radius,
        bright_threshold_override=bright_threshold_override,
        dark_threshold_override=dark_threshold_override,
    )
    low_result = detect_aia304_candidates(
        low_pixels, target_width, target_width,
        center_x=low_geometry.center_x,
        center_y=low_geometry.center_y,
        radius=low_geometry.radius,
        bright_threshold_override=bright_threshold_override,
        dark_threshold_override=dark_threshold_override,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    resampled_path = output_dir / f"frame_{image_id}_native_resampled_{target_width}.png"
    if not locally_resampled.save(str(resampled_path), "PNG"):
        raise OSError(f"Не удалось сохранить {resampled_path}")

    from solar_wind.data.providers.helioviewer import fetch_aia304_wcs_metadata

    wcs_metadata = fetch_aia304_wcs_metadata(image_id)
    if not wcs_metadata.ready_for_heliographic_projection:
        raise ValueError(
            f"Кадр {image_id}: WCS/observer metadata недостаточны для проекции: "
            f"WCS={wcs_metadata.missing_wcs_fields}, "
            f"observer={wcs_metadata.missing_observer_fields}, "
            f"orientation={wcs_metadata.missing_orientation_fields}"
        )

    return {
        "image_id": image_id,
        "wcs": dict(wcs_metadata.fits_header),
        "observed_at": wcs_metadata.fits_header.get("DATE-OBS"),
        "native_size": [native.width(), native.height()],
        "comparison_size": [target_width, target_width],
        "resampling": "Qt SmoothTransformation",
        "low_image_source": low_image_source,
        "geometry": {
            "native_resampled": {
                "center_x": native_geometry.center_x,
                "center_y": native_geometry.center_y,
                "radius": native_geometry.radius,
            },
            "helioviewer_1024": {
                "center_x": low_geometry.center_x,
                "center_y": low_geometry.center_y,
                "radius": low_geometry.radius,
            },
        },
        "pixel_difference": image_difference_stats(native_pixels, low_pixels),
        "detector": {
            "native_locally_resampled": {
                **_candidate_summary(native_result, native_geometry.radius),
                "candidates": {
                    "bright_off_limb": _candidate_records(native_result.prominences, native_geometry, target_width),
                    "dark_on_disk": _candidate_records(native_result.filaments, native_geometry, target_width),
                },
            },
            "helioviewer_download_1024": {
                **_candidate_summary(low_result, low_geometry.radius),
                "candidates": {
                    "bright_off_limb": _candidate_records(low_result.prominences, low_geometry, target_width),
                    "dark_on_disk": _candidate_records(low_result.filaments, low_geometry, target_width),
                },
            },
        },
        "resampled_image": resampled_path.name,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--native-dir", type=Path,
        default=Path("artifacts/aia304-native-validation-paginated"),
    )
    parser.add_argument(
        "--low-dir", type=Path,
        default=Path("artifacts/aia304-limb-margin"),
    )
    parser.add_argument(
        "--output-dir", type=Path,
        default=Path("artifacts/aia304-resampling-comparison"),
    )
    parser.add_argument("--target-width", type=int, default=1024)
    parser.add_argument(
        "--shared-bright-threshold", type=float, default=None,
        help="Одинаковый порог яркого остатка для обеих версий изображения.",
    )
    parser.add_argument(
        "--shared-dark-threshold", type=float, default=None,
        help="Одинаковый порог тёмного остатка для обеих версий изображения.",
    )
    args = parser.parse_args()

    if args.target_width < 64:
        parser.error("--target-width должен быть не меньше 64.")

    native_report = json.loads((args.native_dir / "report.json").read_text())
    low_report = json.loads((args.low_dir / "report.json").read_text())
    native_frames = {item["image_id"]: item for item in native_report["frames"]}
    low_frames = {item["image_id"]: item for item in low_report["frames"]}
    common_ids = sorted(native_frames.keys() & low_frames.keys())
    if not common_ids:
        parser.error("В отчётах нет общих Helioviewer image ID.")

    frames = [
        compare_frame(
            args.native_dir, args.low_dir, args.output_dir,
            native_frames[image_id], low_frames[image_id], args.target_width,
            args.shared_bright_threshold, args.shared_dark_threshold,
        )
        for image_id in common_ids
    ]
    report = {
        "method": "same detector on native frames locally downsampled and Helioviewer 1024 downloads",
        "resampling": "PySide6 QImage SmoothTransformation",
        "target_width": args.target_width,
        "threshold_overrides": {
            "bright": args.shared_bright_threshold,
            "dark": args.shared_dark_threshold,
        },
        "frames_compared": len(frames),
        "image_ids": common_ids,
        "limitations": [
            "This compares image products and detector behavior, not physical event truth.",
            "The local interpolation method is explicit but is not asserted to reproduce Helioviewer server resampling.",
            "Differences may include JPEG encoding, scaling kernel, registration, and image-product processing.",
            "Candidate confidence is not a probability; candidate counts are not event counts.",
            "Threshold overrides are experimental and do not change production defaults.",
        ],
        "frames": frames,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.output_dir / "report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(f"Отчёт: {report_path}")
    print(f"Кадров сравнено: {len(frames)}")
    for frame in frames:
        native = frame["detector"]["native_locally_resampled"]
        low = frame["detector"]["helioviewer_download_1024"]
        print(
            f"[{frame['image_id']}] "
            f"bright local={native['bright_off_limb']['count']} "
            f"Helioviewer={low['bright_off_limb']['count']}; "
            f"dark local={native['dark_on_disk']['count']} "
            f"Helioviewer={low['dark_on_disk']['count']}; "
            f"MAE={frame['pixel_difference']['mae']:.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
