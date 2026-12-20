"""Acquire an hourly AIA 304 sequence and run timestamp-aware continuity diagnostics.

The 25 requested times cover one UTC day, inclusive. Each selected Helioviewer
image ID is verified across native and 1024-pixel downloads before analysis.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx

from solar_wind.analysis.solar_geometry import (
    scale_solar_disk_geometry,
    solar_disk_geometry_from_header,
)
from solar_wind.data.providers.helioviewer import (
    AIA_304_SOURCE_ID,
    API_BASE,
    MAX_IMAGE_BYTES,
    fetch_aia304_wcs_metadata,
)
from solar_wind.data.providers.network import normalize_proxy_environment

try:
    from .aia304_temporal_continuity import analyze
    from .compare_aia304_resolutions import compare_frame
except ImportError:
    from aia304_temporal_continuity import analyze
    from compare_aia304_resolutions import compare_frame


def hourly_schedule(start: datetime, hours: int = 24) -> list[datetime]:
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("start must be timezone-aware")
    if isinstance(hours, bool) or not isinstance(hours, int) or hours < 1:
        raise ValueError("hours must be a positive integer")
    utc_start = start.astimezone(UTC)
    return [utc_start + timedelta(hours=step) for step in range(hours + 1)]


def _save_jpeg(data: bytes, path: Path) -> None:
    from PySide6.QtGui import QImage

    image = QImage.fromData(data, "JPG")
    if image.isNull() or image.width() != image.height():
        raise ValueError(f"Invalid square JPEG returned for {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(path), "PNG"):
        raise OSError(f"Could not save {path}")


def _fetch_pair(moment: datetime, attempts: int = 3):
    last_error = None
    normalize_proxy_environment()
    for attempt in range(attempts):
        try:
            date_value = moment.astimezone(UTC).isoformat(
                timespec="seconds"
            ).replace("+00:00", "Z")
            with httpx.Client(
                timeout=httpx.Timeout(60.0, connect=20.0),
                follow_redirects=True,
                headers={"User-Agent": "SolarWind/0.4"},
            ) as client:
                response = client.get(
                    f"{API_BASE}/getClosestImage/",
                    params={"date": date_value, "sourceId": AIA_304_SOURCE_ID},
                )
                response.raise_for_status()
                metadata = response.json()
                if not isinstance(metadata, dict):
                    raise ValueError("Helioviewer returned invalid closest-image metadata")
                image_id = int(metadata.get('id', 0))
                if image_id <= 0:
                    raise ValueError("Helioviewer did not return a valid image ID")
                wcs = fetch_aia304_wcs_metadata(image_id, client=client)
                geometry = solar_disk_geometry_from_header(wcs.fits_header)
                observed_at = str(wcs.fits_header.get('DATE-OBS') or '')
                if not observed_at:
                    raise ValueError(f"Image {image_id} has no FITS DATE-OBS")

                def download(width: int, image_id: int = image_id) -> bytes:
                    image_response = client.get(
                        f"{API_BASE}/downloadImage/",
                        params={"id": image_id, "width": width, "type": "jpg"},
                    )
                    image_response.raise_for_status()
                    data = image_response.content
                    if not data or len(data) > MAX_IMAGE_BYTES or not data.startswith(b'\xff\xd8\xff'):
                        raise ValueError(f"Invalid JPEG payload for image {image_id} at width {width}")
                    return data

                native = SimpleNamespace(
                    image=download(4096), image_id=image_id, geometry=geometry,
                    observed_at=observed_at,
                )
                low = SimpleNamespace(
                    image=download(1024), image_id=image_id, geometry=geometry,
                    observed_at=observed_at,
                )
            return native, low
        except Exception as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(2 ** attempt)
    raise RuntimeError(
        f"Failed to fetch {moment.isoformat()} after {attempts} attempts: {last_error!r}"
    ) from last_error

def acquire(start: datetime, output: Path, bright: float, dark: float) -> dict:
    native_dir = output / "native"
    low_dir = output / "helioviewer-1024"
    comparison_dir = output / "comparison"
    native_dir.mkdir(parents=True, exist_ok=True)
    low_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    schedule = hourly_schedule(start, 24)
    seen_ids: set[int] = set()

    for index, moment in enumerate(schedule, start=1):
        native, low = _fetch_pair(moment)
        if native.image_id in seen_ids:
            raise RuntimeError(
                f"Helioviewer selected duplicate image ID {native.image_id}; "
                "hourly sequence would not contain 25 distinct observations."
            )
        seen_ids.add(native.image_id)

        native_name = f"frame_{native.image_id}_4096.png"
        low_name = f"frame_{low.image_id}_1024.png"
        _save_jpeg(native.image, native_dir / native_name)
        _save_jpeg(low.image, low_dir / low_name)

        native_record = {
            "image_id": native.image_id,
            "requested_at": moment.isoformat(),
            "files": {"original_png": native_name},
            "disk_geometry": {
                "center_x": native.geometry.center_x,
                "center_y": native.geometry.center_y,
                "radius": native.geometry.radius,
                "source": native.geometry.source,
            },
        }
        low_geometry = scale_solar_disk_geometry(
            native.geometry,
            source_width=4096,
            source_height=4096,
            target_width=1024,
            target_height=1024,
        )
        low_record = {
            "image_id": low.image_id,
            "requested_at": moment.isoformat(),
            "files": {"original_png": low_name},
            "disk_geometry": {
                "center_x": low_geometry.center_x,
                "center_y": low_geometry.center_y,
                "radius": low_geometry.radius,
                "source": low_geometry.source,
            },
        }
        frame = compare_frame(
            native_dir, low_dir, comparison_dir,
            native_record, low_record, 1024, bright, dark,
        )
        frame["requested_at"] = moment.isoformat()
        frames.append(frame)
        print(
            f"[{index:02d}/25] requested={moment.isoformat()} "
            f"observed={frame['observed_at']} id={frame['image_id']} "
            f"bright={frame['detector']['native_locally_resampled']['bright_off_limb']['count']}/"
            f"{frame['detector']['helioviewer_download_1024']['bright_off_limb']['count']} "
            f"dark={frame['detector']['native_locally_resampled']['dark_on_disk']['count']}/"
            f"{frame['detector']['helioviewer_download_1024']['dark_on_disk']['count']}",
            flush=True,
        )

    report = {
        "method": "hourly 25-snapshot AIA 304 sequence; exact image IDs; shared detector thresholds",
        "requested_start": schedule[0].isoformat(),
        "requested_end": schedule[-1].isoformat(),
        "requested_cadence_hours": 1,
        "frames_requested": len(schedule),
        "frames_succeeded": len(frames),
        "image_ids": [frame["image_id"] for frame in frames],
        "threshold_overrides": {"bright": bright, "dark": dark},
        "frames": frames,
        "limitations": [
            "getClosestImage selects the nearest available observation; actual DATE-OBS values may not be exactly one hour apart.",
            "Native locally resampled and Helioviewer 1024 products are not guaranteed to have identical processing or interpolation.",
            "Candidate counts are not physical event counts and confidence is not a probability.",
        ],
    }
    output.mkdir(parents=True, exist_ok=True)
    report_path = output / "report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    continuity = analyze(report)
    continuity_path = output / "temporal-continuity.json"
    continuity_path.write_text(
        json.dumps(continuity, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {"report": report, "continuity": continuity}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2026-12-18T00:00:00+00:00")
    parser.add_argument("--output", type=Path, default=Path("artifacts/aia304-hourly"))
    parser.add_argument("--shared-bright-threshold", type=float, default=144.5)
    parser.add_argument("--shared-dark-threshold", type=float, default=214.7321)
    args = parser.parse_args()
    try:
        start = datetime.fromisoformat(args.start)
        result = acquire(
            start, args.output,
            args.shared_bright_threshold, args.shared_dark_threshold,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        parser.error(str(exc))
    print(f"Hourly report: {args.output / 'report.json'}")
    print(f"Continuity report: {args.output / 'temporal-continuity.json'}")
    for source, features in result["continuity"]["solar_rotation_corrected_dark_on_disk"].items():
        for threshold, item in features.items():
            summary = item["summary"]
            print(
                f"ROTATION {source} gate={threshold}: "
                f"links={summary['one_to_one_links']} "
                f"tracks>=3={summary['tracks_observed_in_3_or_more_snapshots']} "
                f"max={summary['max_observations_per_track']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
