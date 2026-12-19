"""Solar-surface temporal association using AIA WCS and differential rotation.

Only on-disk candidates are propagated. Off-limb structures are deliberately
excluded because their heights and three-dimensional trajectories are unknown.
"""
from __future__ import annotations

from math import hypot, isfinite
from typing import Mapping


def _dependencies():
    try:
        import astropy.units as u
        from astropy.coordinates import SkyCoord
        from astropy.time import Time
        from astropy.wcs import WCS
        from sunpy.coordinates import frames, transform_with_sun_center
        from sunpy.sun.models import differential_rotation
    except ImportError as exc:
        raise RuntimeError(
            "Для коррекции вращения нужны дополнительные зависимости astronomy: astropy и sunpy."
        ) from exc
    return u, SkyCoord, Time, WCS, frames, transform_with_sun_center, differential_rotation


def _header_number(header: Mapping[str, object], key: str) -> float:
    try:
        value = float(header[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"В FITS/WCS отсутствует корректное поле {key}.") from exc
    if not isfinite(value):
        raise ValueError(f"Поле {key} должно быть конечным числом.")
    return value


def _observation_context(header: Mapping[str, object]):
    u, SkyCoord, Time, _, frames, _, _ = _dependencies()
    date_obs = str(header.get("DATE-OBS", "")).strip()
    if not date_obs:
        raise ValueError("В FITS/WCS отсутствует DATE-OBS.")
    try:
        obstime = Time(date_obs)
    except Exception as exc:
        raise ValueError(f"Некорректное DATE-OBS: {date_obs}") from exc
    latitude_key = "HGLT_OBS" if "HGLT_OBS" in header else "CRLT_OBS"
    latitude = _header_number(header, latitude_key)
    distance_m = _header_number(header, "DSUN_OBS")
    if distance_m <= 0:
        raise ValueError("DSUN_OBS должен быть положительным.")
    rsun_m = _header_number(header, "RSUN_REF") if "RSUN_REF" in header else 695700000.0
    if rsun_m <= 0:
        raise ValueError("RSUN_REF должен быть положительным.")
    observer = SkyCoord(
        0 * u.deg,
        latitude * u.deg,
        distance_m * u.m,
        frame=frames.HeliographicStonyhurst,
        obstime=obstime,
    )
    return obstime, observer, rsun_m * u.m


def _wcs(header: Mapping[str, object]):
    _, _, _, WCS, _, _, _ = _dependencies()
    required = ("CTYPE1", "CTYPE2", "CRPIX1", "CRPIX2", "CRVAL1",
                "CRVAL2", "CDELT1", "CDELT2")
    missing = [key for key in required if key not in header]
    if missing:
        raise ValueError(f"Неполный WCS: {', '.join(missing)}.")
    try:
        from astropy.io.fits import Header
        fits_header = Header()
        for key, value in header.items():
            try:
                normalized_key = str(key).upper()
                if normalized_key in {
                    "CRPIX1", "CRPIX2", "CRVAL1", "CRVAL2", "CDELT1", "CDELT2",
                    "CROTA2", "DSUN_OBS", "HGLT_OBS", "CRLT_OBS", "CRLN_OBS",
                    "RSUN_REF", "PC1_1", "PC1_2", "PC2_1", "PC2_2",
                    "CD1_1", "CD1_2", "CD2_1", "CD2_2",
                }:
                    value = float(value)
                elif normalized_key in {"NAXIS1", "NAXIS2"}:
                    value = int(value)
                fits_header[normalized_key] = value
            except (TypeError, ValueError, KeyError):
                continue
        result = WCS(fits_header, naxis=2)
    except Exception as exc:
        raise ValueError("Не удалось построить двумерный AIA WCS.") from exc
    if result.pixel_n_dim != 2 or result.world_n_dim != 2:
        raise ValueError("Для AIA-кандидатов ожидается двумерный WCS.")
    return result


def mask_centroid(candidate: Mapping[str, object]) -> tuple[float, float]:
    """Return the exact pixel centroid from inclusive mask row spans."""
    spans = candidate.get("mask_row_spans")
    if not isinstance(spans, list) or not spans:
        return float(candidate["center_x"]), float(candidate["center_y"])
    count = sum(int(x1) - int(x0) + 1 for _, x0, x1 in spans)
    if count <= 0:
        raise ValueError("Пустая маска кандидата.")
    sum_x = sum((int(x0) + int(x1)) * (int(x1) - int(x0) + 1) / 2
                for _, x0, x1 in spans)
    sum_y = sum(int(y) * (int(x1) - int(x0) + 1) for y, x0, x1 in spans)
    return sum_x / count, sum_y / count


def rotate_surface_pixel(
    x: float,
    y: float,
    source_header: Mapping[str, object],
    target_header: Mapping[str, object],
    *,
    model: str = "snodgrass",
) -> tuple[float, float]:
    """Propagate an on-disk pixel to a later AIA image using solar rotation."""
    u, SkyCoord, Time, _, frames, transform_with_sun_center, differential_rotation = _dependencies()
    source_wcs = _wcs(source_header)
    target_wcs = _wcs(target_header)
    source_time, source_observer, rsun = _observation_context(source_header)
    target_time, target_observer, _ = _observation_context(target_header)
    if target_time <= source_time:
        raise ValueError("Кадры должны быть строго упорядочены по DATE-OBS.")
    try:
        world_x, world_y = source_wcs.pixel_to_world_values(float(x), float(y))
        unit_x = u.Unit(source_wcs.wcs.cunit[0] or "deg")
        unit_y = u.Unit(source_wcs.wcs.cunit[1] or "deg")
        source_frame = frames.Helioprojective(
            observer=source_observer, obstime=source_time, rsun=rsun
        )
        coordinate = SkyCoord(
            world_x * unit_x,
            world_y * unit_y,
            frame=source_frame,
        ).make_3d()
        if not bool(coordinate.is_visible()):
            raise ValueError("Кандидат не находится на видимой поверхности Солнца.")
        heliographic = coordinate.transform_to(frames.HeliographicStonyhurst)
        duration = (target_time - source_time).to(u.s)
        longitude_delta = differential_rotation(
            duration,
            heliographic.lat.to(u.deg),
            model=model,
            frame_time="sidereal",
        )
        rotated_heliographic = SkyCoord(
            heliographic.lon + longitude_delta,
            heliographic.lat,
            heliographic.radius,
            obstime=source_time,
            frame=frames.HeliographicStonyhurst,
        )
        target_hpc_frame = source_frame.replicate_without_data(
            observer=target_observer,
            obstime=target_time,
        )
        with transform_with_sun_center():
            rotated = rotated_heliographic.transform_to(target_hpc_frame)
        target_unit_x = u.Unit(target_wcs.wcs.cunit[0] or "deg")
        target_unit_y = u.Unit(target_wcs.wcs.cunit[1] or "deg")
        px, py = target_wcs.world_to_pixel_values(
            rotated.Tx.to_value(target_unit_x),
            rotated.Ty.to_value(target_unit_y),
        )
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Не удалось выполнить WCS-проекцию/коррекцию вращения.") from exc
    if not (isfinite(float(px)) and isfinite(float(py))):
        raise ValueError("Коррекция вращения дала неконечные пиксельные координаты.")
    return float(px), float(py)


def match_rotated_adjacent(
    previous: list[dict],
    current: list[dict],
    previous_header: Mapping[str, object],
    current_header: Mapping[str, object],
    target_radius_pixels: float,
    max_distance_rsun: float,
    *,
    model: str = "snodgrass",
) -> dict:
    """Compare current candidates to rotation-projected previous centroids."""
    if target_radius_pixels <= 0 or max_distance_rsun < 0:
        raise ValueError("Некорректный радиус или порог сопоставления.")
    projected = []
    failed = []
    for index, candidate in enumerate(previous):
        x, y = mask_centroid(candidate)
        try:
            px, py = rotate_surface_pixel(
                x, y, previous_header, current_header, model=model
            )
            projected.append((index, px, py))
        except ValueError as exc:
            failed.append({"previous_candidate_index": index, "reason": str(exc)})

    target_centers = [mask_centroid(item) for item in current]
    edges = []
    left_degree = [0] * len(previous)
    right_degree = [0] * len(current)
    for old_index, px, py in projected:
        for new_index, (cx, cy) in enumerate(target_centers):
            distance = hypot(px - cx, py - cy) / target_radius_pixels
            if distance <= max_distance_rsun:
                left_degree[old_index] += 1
                right_degree[new_index] += 1
                edges.append({
                    "previous_candidate_index": old_index,
                    "current_candidate_index": new_index,
                    "predicted_x": px,
                    "predicted_y": py,
                    "observed_x": cx,
                    "observed_y": cy,
                    "rotation_corrected_distance_rsun": distance,
                })
    edges.sort(key=lambda edge: (
        edge["rotation_corrected_distance_rsun"],
        edge["previous_candidate_index"],
        edge["current_candidate_index"],
    ))
    used_left: set[int] = set()
    used_right: set[int] = set()
    pairs = []
    for edge in edges:
        i = edge["previous_candidate_index"]
        j = edge["current_candidate_index"]
        if i not in used_left and j not in used_right:
            used_left.add(i)
            used_right.add(j)
            pairs.append(edge)
    return {
        "previous_candidates": len(previous),
        "current_candidates": len(current),
        "rotation_model": model,
        "proximity_edges": len(edges),
        "one_to_one_links": len(pairs),
        "previous_projection_failures": failed,
        "previous_without_link": [
            i for i, degree in enumerate(left_degree) if degree == 0
        ],
        "current_without_link": [
            j for j, degree in enumerate(right_degree) if degree == 0
        ],
        "pairs": pairs,
    }


def _comparison_header(frame: dict) -> dict:
    """Rescale native FITS WCS onto the 1024px comparison grid."""
    header = dict(frame["wcs"])
    source_width, source_height = frame["native_size"]
    target_width, target_height = frame["comparison_size"]
    scale_x = float(source_width) / float(target_width)
    scale_y = float(source_height) / float(target_height)
    if abs(scale_x - scale_y) > max(scale_x, scale_y) * 1e-3:
        raise ValueError("WCS resampling requires an isotropic image scale.")
    scale = (scale_x + scale_y) / 2.0
    header["CRPIX1"] = str((float(header["CRPIX1"]) - 0.5) / scale + 0.5)
    header["CRPIX2"] = str((float(header["CRPIX2"]) - 0.5) / scale + 0.5)
    has_cd = all(key in header for key in ("CD1_1", "CD1_2", "CD2_1", "CD2_2"))
    if has_cd:
        for key in ("CD1_1", "CD1_2", "CD2_1", "CD2_2"):
            header[key] = str(float(header[key]) * scale)
    else:
        header["CDELT1"] = str(float(header["CDELT1"]) * scale)
        header["CDELT2"] = str(float(header["CDELT2"]) * scale)
    header["NAXIS1"] = str(target_width)
    header["NAXIS2"] = str(target_height)
    return header


def track_surface_sequence(
    frames: list[dict],
    max_distance_rsun: float,
    source: str,
    *,
    model: str = "snodgrass",
) -> dict:
    if len(frames) < 2:
        raise ValueError("Нужно минимум два кадра.")
    if source not in ("native_locally_resampled", "helioviewer_download_1024"):
        raise ValueError("Неизвестный источник кандидатов.")
    candidates = [
        frame["detector"][source]["candidates"]["dark_on_disk"]
        for frame in frames
    ]
    if not any(candidates):
        transitions = [{
            "from_image_id": frames[index]["image_id"],
            "to_image_id": frames[index + 1]["image_id"],
            "from_date_obs": frames[index].get("wcs", {}).get("DATE-OBS"),
            "to_date_obs": frames[index + 1].get("wcs", {}).get("DATE-OBS"),
            "previous_candidates": 0,
            "current_candidates": 0,
            "rotation_model": model,
            "proximity_edges": 0,
            "one_to_one_links": 0,
            "previous_projection_failures": [],
            "previous_without_link": [],
            "current_without_link": [],
            "pairs": [],
            "note": "No dark on-disk candidates; no coordinate propagation required.",
        } for index in range(len(frames) - 1)]
        return {
            "source": source,
            "feature": "dark_on_disk",
            "rotation_model": model,
            "max_step_distance_rsun": max_distance_rsun,
            "candidate_counts": [0 for _ in frames],
            "transitions": transitions,
            "tracks": [],
            "summary": {
                "track_count": 0,
                "tracks_observed_in_2_or_more_snapshots": 0,
                "tracks_observed_in_3_or_more_snapshots": 0,
                "tracks_spanning_all_snapshots": 0,
                "max_observations_per_track": 0,
            },
            "limitations": [
                "No dark on-disk candidates were present in this sequence.",
                "No physical persistence conclusion can be drawn from an empty candidate set.",
            ],
        }
    transitions = []
    for index in range(len(frames) - 1):
        geometry_key = "native_resampled" if source == "native_locally_resampled" else "helioviewer_1024"
        radius = float(frames[index + 1]["geometry"][geometry_key]["radius"])
        transitions.append({
            "from_image_id": frames[index]["image_id"],
            "to_image_id": frames[index + 1]["image_id"],
            "from_date_obs": frames[index]["wcs"]["DATE-OBS"],
            "to_date_obs": frames[index + 1]["wcs"]["DATE-OBS"],
            **match_rotated_adjacent(
                candidates[index],
                candidates[index + 1],
                _comparison_header(frames[index]),
                _comparison_header(frames[index + 1]),
                radius,
                max_distance_rsun,
                model=model,
            ),
        })
    tracks = []
    active = {}
    for candidate_index, candidate in enumerate(candidates[0]):
        x, y = mask_centroid(candidate)
        track_id = len(tracks)
        tracks.append({"track_id": track_id, "observations": [{
            "image_id": frames[0]["image_id"],
            "date_obs": frames[0]["wcs"]["DATE-OBS"],
            "candidate_index": candidate_index,
            "centroid_x": x, "centroid_y": y,
        }]})
        active[candidate_index] = track_id
    for step, transition in enumerate(transitions):
        next_active = {}
        for pair in transition["pairs"]:
            old_index = pair["previous_candidate_index"]
            new_index = pair["current_candidate_index"]
            track_id = active[old_index]
            x, y = mask_centroid(candidates[step + 1][new_index])
            tracks[track_id]["observations"].append({
                "image_id": frames[step + 1]["image_id"],
                "date_obs": frames[step + 1]["wcs"]["DATE-OBS"],
                "candidate_index": new_index,
                "centroid_x": x, "centroid_y": y,
                "rotation_corrected_distance_rsun":
                    pair["rotation_corrected_distance_rsun"],
            })
            next_active[new_index] = track_id
        for candidate_index, candidate in enumerate(candidates[step + 1]):
            if candidate_index not in next_active:
                x, y = mask_centroid(candidate)
                track_id = len(tracks)
                tracks.append({"track_id": track_id, "observations": [{
                    "image_id": frames[step + 1]["image_id"],
                    "date_obs": frames[step + 1]["wcs"]["DATE-OBS"],
                    "candidate_index": candidate_index,
                    "centroid_x": x, "centroid_y": y,
                }]})
                next_active[candidate_index] = track_id
        active = next_active
    lengths = [len(item["observations"]) for item in tracks]
    return {
        "source": source,
        "feature": "dark_on_disk",
        "rotation_model": model,
        "max_step_distance_rsun": max_distance_rsun,
        "candidate_counts": [len(items) for items in candidates],
        "transitions": transitions,
        "tracks": tracks,
        "summary": {
            "track_count": len(tracks),
            "tracks_observed_in_2_or_more_snapshots": sum(n >= 2 for n in lengths),
            "tracks_observed_in_3_or_more_snapshots": sum(n >= 3 for n in lengths),
            "tracks_spanning_all_snapshots": sum(n == len(frames) for n in lengths),
            "max_observations_per_track": max(lengths, default=0),
        },
        "limitations": [
            "Only on-disk candidates are propagated; off-limb prominence heights are unknown.",
            "The detector's bounding-component mask centroid is used as a surface point.",
            "The Snodgrass differential-rotation law is a model, not a measured motion for each feature.",
            "Projection assumes the supplied WCS/observer metadata are correct and each candidate lies on the photospheric/chromospheric surface.",
            "AIA 304 structures can extend above the surface; the surface assumption is approximate.",
            "Greedy one-to-one assignment is deterministic, not globally optimal; no gaps are bridged.",
            "Tracks remain hypotheses, not confirmed physical identities.",
        ],
    }
