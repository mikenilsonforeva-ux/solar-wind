"""Build a visual review set for the experimental AIA 304 detector.

Example:
  python tools/validate_aia304.py \
    --at 2026-12-18T00:00:00Z \
    --at 2026-12-18T12:00:00Z \
    --at 2026-12-19T00:00:00Z
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from math import pi
from pathlib import Path

from solar_wind.analysis.aia_features import detect_aia304_candidates
from solar_wind.analysis.solar_geometry import scale_solar_disk_geometry
from solar_wind.analysis.temporal_features import build_candidate_tracks
from solar_wind.data.providers.helioviewer import (
    fetch_aia304_image,
    fetch_aia304_wcs_metadata,
)


def parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp and require an explicit timezone."""
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        moment = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Некорректная дата: {value}") from exc
    if moment.tzinfo is None:
        raise argparse.ArgumentTypeError(
            f"Укажите часовой пояс в timestamp: {value}"
        )
    return moment.astimezone(timezone.utc)


def image_pixels(image) -> bytes:
    from PySide6.QtGui import QImage

    gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
    stride = gray.bytesPerLine()
    raw = bytes(gray.constBits())
    return b"".join(
        raw[row * stride:row * stride + gray.width()]
        for row in range(gray.height())
    )


def candidate_record(candidate, solar_radius_pixels: float) -> dict:
    record = asdict(candidate)
    record["area_fraction_of_solar_disk"] = (
        candidate.pixels / (pi * solar_radius_pixels ** 2)
    )
    record["bbox_width_solar_radii"] = candidate.width / solar_radius_pixels
    record["bbox_height_solar_radii"] = candidate.height / solar_radius_pixels
    record["confidence_interpretation"] = (
        "normalized contrast score; not a probability"
    )
    return record


def validate_frame(
    requested_at: datetime, output_dir: Path, index: int, image_width: int
) -> dict:
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QColor, QImage, QPainter, QPen

    result = fetch_aia304_image(
        requested_at=requested_at, image_width=image_width
    )
    try:
        wcs = fetch_aia304_wcs_metadata(result.image_id)
        wcs_report = {
            "status": "ok",
            "fits_header": dict(wcs.fits_header),
            "has_complete_wcs": wcs.has_complete_wcs,
            "missing_wcs_fields": list(wcs.missing_wcs_fields),
            "has_observer_geometry": wcs.has_observer_geometry,
            "missing_observer_fields": list(wcs.missing_observer_fields),
            "has_orientation": wcs.has_orientation,
            "missing_orientation_fields": list(wcs.missing_orientation_fields),
            "ready_for_heliographic_projection": (
                wcs.ready_for_heliographic_projection
            ),
        }
    except Exception as exc:
        # Metadata inspection must not suppress the existing image analysis.
        wcs_report = {"status": "error", "error": str(exc)}
    source = QImage.fromData(result.image, "JPG")
    if source.isNull():
        raise ValueError(f"Не удалось декодировать кадр Helioviewer #{result.image_id}")

    gray = source.convertToFormat(QImage.Format.Format_Grayscale8)
    metadata = result.metadata
    geometry = scale_solar_disk_geometry(
        result.geometry,
        source_width=int(metadata["width"]),
        source_height=int(metadata["height"]),
        target_width=gray.width(),
        target_height=gray.height(),
    )
    detected = detect_aia304_candidates(
        image_pixels(gray),
        gray.width(),
        gray.height(),
        center_x=geometry.center_x,
        center_y=geometry.center_y,
        radius=geometry.radius,
    )

    stem = f"frame_{index:02d}_{result.image_id}"
    original_path = output_dir / f"{stem}.png"
    overlay_path = output_dir / f"{stem}_candidates.png"
    if not source.save(str(original_path), "PNG"):
        raise OSError(f"Не удалось сохранить {original_path}")

    overlay = source.convertToFormat(QImage.Format.Format_RGB32)
    painter = QPainter(overlay)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    for candidate in (*detected.prominences, *detected.filaments):
        color = (
            QColor(255, 190, 60)
            if candidate.kind == "prominence_candidate"
            else QColor(70, 220, 230)
        )
        painter.setPen(QPen(color, max(2, round(overlay.width() / 512))))
        painter.drawRect(QRect(
            candidate.x,
            candidate.y,
            candidate.width,
            candidate.height,
        ))
    painter.end()
    if not overlay.save(str(overlay_path), "PNG"):
        raise OSError(f"Не удалось сохранить {overlay_path}")

    return {
        "sequence_index": index,
        "requested_at": requested_at.isoformat(),
        "observed_at": result.observed_at,
        "image_id": result.image_id,
        "wcs_metadata": wcs_report,
        "source_id": 13,
        "source": "SDO/AIA 304 Å via Helioviewer",
        "image_size": {"width": gray.width(), "height": gray.height()},
        "requested_download_width": result.requested_width,
        "wcs_resampling_required": (
            gray.width() != int(metadata["width"])
            or gray.height() != int(metadata["height"])
        ),
        "disk_geometry": {
            "center_x": geometry.center_x,
            "center_y": geometry.center_y,
            "radius": geometry.radius,
            "source": geometry.source,
        },
        "thresholds": {
            "bright_residual": detected.bright_threshold,
            "dark_residual": detected.dark_threshold,
        },
        "candidate_counts": {
            "bright_off_limb": len(detected.prominences),
            "dark_on_disk": len(detected.filaments),
        },
        "candidates": {
            "bright_off_limb": [
                candidate_record(item, geometry.radius) for item in detected.prominences
            ],
            "dark_on_disk": [
                candidate_record(item, geometry.radius) for item in detected.filaments
            ],
        },
        "files": {
            "original_png": original_path.name,
            "candidate_overlay_png": overlay_path.name,
        },
        "scientific_status": (
            "Unvalidated experimental contrast candidates; visual review "
            "and independent annotations are required."
        ),
    }



def create_review_montage(image_paths: list[Path], output_path: Path) -> bool:
    """Create an unlabeled contact sheet without requiring a GUI application."""
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QImage, QPainter

    valid_images = []
    for path in image_paths:
        image = QImage(str(path))
        if not image.isNull():
            valid_images.append(image)
    if not valid_images:
        return False

    tile = 320
    columns = 2
    rows = (len(valid_images) + columns - 1) // columns
    montage = QImage(
        columns * tile,
        rows * tile,
        QImage.Format.Format_RGB32,
    )
    montage.fill(QColor(24, 27, 32))
    painter = QPainter(montage)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    for index, image in enumerate(valid_images):
        column, row = index % columns, index // columns
        x, y = column * tile, row * tile
        scaled = image.scaled(
            tile, tile,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        painter.drawImage(
            QRect(
                x + (tile - scaled.width()) // 2,
                y + (tile - scaled.height()) // 2,
                scaled.width(),
                scaled.height(),
            ),
            scaled,
        )

    painter.end()
    return montage.save(str(output_path), "JPEG", 82)


def candidate_detail_page_ranges(
    item_count: int, *, columns: int = 4, max_rows: int = 300
) -> list[tuple[int, int]]:
    """Split detail tiles into pages that stay below Qt's image-size limit."""
    if item_count < 0 or columns < 1 or max_rows < 1:
        raise ValueError("Количество элементов, колонок и строк заданы некорректно.")
    per_page = columns * max_rows
    return [
        (start, min(start + per_page, item_count))
        for start in range(0, item_count, per_page)
    ]


def create_candidate_detail_montage(
    frames: list[dict], output_dir: Path, output_path: Path
) -> tuple[bool, list[dict], list[str]]:
    """Create paginated enlarged, context-preserving candidate crops."""
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QImage, QPainter

    tile = 192
    crop_size = 128
    columns = 4
    entries: list[dict] = []
    crops: list[QImage] = []

    for frame in frames:
        overlay_path = output_dir / frame["files"]["candidate_overlay_png"]
        image = QImage(str(overlay_path))
        if image.isNull():
            continue
        for kind, candidates in frame["candidates"].items():
            for candidate in candidates:
                center_x = candidate["x"] + candidate["width"] // 2
                center_y = candidate["y"] + candidate["height"] // 2
                left = max(0, min(image.width() - crop_size, center_x - crop_size // 2))
                top = max(0, min(image.height() - crop_size, center_y - crop_size // 2))
                crop = image.copy(QRect(left, top, crop_size, crop_size))
                crops.append(crop)
                entries.append({
                    "tile": len(entries),
                    "requested_at": frame["requested_at"],
                    "image_id": frame["image_id"],
                    "kind": kind,
                    "x": candidate["x"],
                    "y": candidate["y"],
                    "width": candidate["width"],
                    "height": candidate["height"],
                    "pixels": candidate["pixels"],
                    "confidence": candidate["confidence"],
                    "crop_origin": {"x": left, "y": top},
                })

    if not crops:
        return False, entries, []

    page_ranges = candidate_detail_page_ranges(
        len(crops), columns=columns, max_rows=300
    )
    created_paths: list[str] = []
    all_created = True
    for page_number, (start, end) in enumerate(page_ranges, start=1):
        page_crops = crops[start:end]
        rows = (len(page_crops) + columns - 1) // columns
        montage = QImage(
            columns * tile, rows * tile, QImage.Format.Format_RGB32
        )
        montage.fill(QColor(18, 20, 24))
        painter = QPainter(montage)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        for local_index, crop in enumerate(page_crops):
            scaled = crop.scaled(
                tile, tile,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawImage(
                QRect(
                    (local_index % columns) * tile,
                    (local_index // columns) * tile,
                    tile,
                    tile,
                ),
                scaled,
            )
        painter.end()

        page_path = (
            output_path
            if page_number == 1
            else output_path.with_name(
                f"{output_path.stem}_page_{page_number:02d}{output_path.suffix}"
            )
        )
        page_created = montage.save(str(page_path), "JPEG", 88)
        all_created = all_created and page_created
        if page_created:
            created_paths.append(page_path.name)
        for entry in entries[start:end]:
            entry["page"] = page_number
            entry["tile_on_page"] = entry["tile"] - start

    return all_created, entries, created_paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--at",
        dest="timestamps",
        action="append",
        type=parse_timestamp,
        required=True,
        help="ISO-8601 timestamp with timezone; may be supplied multiple times",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/aia304-validation"),
    )
    parser.add_argument(
        "--image-width",
        type=int,
        default=1024,
        choices=(1024, 2048, 4096),
        help="Rendered image width; use 4096 to avoid downsampling native AIA frames",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    frames = []
    errors = []
    for index, moment in enumerate(args.timestamps, start=1):
        try:
            frame = validate_frame(
                moment, args.output_dir, index, args.image_width
            )
            frames.append(frame)
            print(
                f"[OK] requested={frame['requested_at']} "
                f"observed={frame['observed_at']} id={frame['image_id']} "
                f"bright={frame['candidate_counts']['bright_off_limb']} "
                f"dark={frame['candidate_counts']['dark_on_disk']}"
            )
        except Exception as exc:
            errors.append({"requested_at": moment.isoformat(), "error": str(exc)})
            print(f"[ERROR] {moment.isoformat()}: {exc}", file=sys.stderr)

    montage_path = args.output_dir / "review_montage.jpg"
    try:
        montage_created = create_review_montage(
            [
                args.output_dir / frame["files"]["candidate_overlay_png"]
                for frame in frames
            ],
            montage_path,
        )
    except Exception as exc:
        montage_created = False
        print(f"[WARNING] Не удалось создать montage: {exc}", file=sys.stderr)
    ids = [frame["image_id"] for frame in frames]
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "frames_requested": len(args.timestamps),
        "frames_succeeded": len(frames),
        "duplicate_image_ids": sorted({
            image_id for image_id in ids if ids.count(image_id) > 1
        }),
        "frames": frames,
        "review_montage": montage_path.name if montage_created else None,
        "errors": errors,
        "limitations": [
            "Candidate counts are not detection accuracy metrics.",
            "No ground-truth labels or confirmed event catalogue is used.",
            "Confidence is a normalized contrast score, not a probability.",
            "Frames may resolve to the same nearest Helioviewer image; inspect image IDs.",
            "At native 4096 width, source-image WCS can be applied without resize resampling.",
            "At smaller widths, pixel-origin convention for Helioviewer server resizing remains unverified.",
        ],
    }
    detail_path = args.output_dir / "candidate_detail_montage.jpg"
    try:
        detail_created, detail_entries, detail_pages = create_candidate_detail_montage(
            frames, args.output_dir, detail_path
        )
    except Exception as exc:
        detail_created, detail_entries, detail_pages = False, [], []
        print(f"[WARNING] Не удалось создать candidate detail montage: {exc}", file=sys.stderr)

    report["candidate_detail_montage"] = detail_pages[0] if detail_pages else None
    report["candidate_detail_montages"] = detail_pages
    report["candidate_detail_pages_created"] = len(detail_pages)
    report["candidate_detail_tiles"] = detail_entries
    report["temporal_association"] = {
        "method": "adjacent-frame greedy matching in image-plane polar coordinates",
        "max_angular_distance_deg": 12.0,
        "max_radial_distance_rsun": 0.08,
        "solar_rotation_compensation": False,
        "physical_event_identification": False,
        "bright_off_limb_tracks": build_candidate_tracks(
            frames, kind="bright_off_limb"
        ),
        "dark_on_disk_tracks": build_candidate_tracks(
            frames, kind="dark_on_disk"
        ),
        "interpretation": (
            "Repeated image-plane candidates only; not proof of a persistent "
            "solar structure. No solar-rotation or projection correction."
        ),
    }

    report_path = args.output_dir / "report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Отчёт: {report_path}")
    print(f"Кадров обработано: {len(frames)}/{len(args.timestamps)}")
    return 0 if frames and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
