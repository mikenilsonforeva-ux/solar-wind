"""Experimental feature candidates in SDO/AIA grayscale images.

This is a contrast-based screening aid, not a calibrated solar-feature classifier.
Disk geometry must be supplied by the caller; no WCS or limb is inferred here.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median


@dataclass(frozen=True, slots=True)
class FeatureCandidate:
    kind: str
    x: int
    y: int
    width: int
    height: int
    pixels: int
    confidence: float


@dataclass(frozen=True, slots=True)
class DetectionResult:
    prominences: tuple[FeatureCandidate, ...]
    filaments: tuple[FeatureCandidate, ...]
    bright_threshold: float | None
    dark_threshold: float | None


def _components(
    pixels: bytes,
    width: int,
    height: int,
    predicate,
    *,
    min_pixels: int,
    kind: str,
) -> list[FeatureCandidate]:
    visited = bytearray(width * height)
    found: list[FeatureCandidate] = []
    for index, value in enumerate(pixels):
        if visited[index] or not predicate(index, value):
            continue
        visited[index] = 1
        stack = [index]
        count = 0
        min_x = max_x = index % width
        min_y = max_y = index // width
        while stack:
            current = stack.pop()
            x, y = current % width, current // width
            count += 1
            min_x, max_x = min(min_x, x), max(max_x, x)
            min_y, max_y = min(min_y, y), max(max_y, y)
            for ny in range(max(0, y - 1), min(height, y + 2)):
                row = ny * width
                for nx in range(max(0, x - 1), min(width, x + 2)):
                    neighbour = row + nx
                    if not visited[neighbour] and predicate(neighbour, pixels[neighbour]):
                        visited[neighbour] = 1
                        stack.append(neighbour)
        if count >= min_pixels:
            found.append(FeatureCandidate(
                kind, min_x, min_y, max_x - min_x + 1,
                max_y - min_y + 1, count, 0.0,
            ))
    return found


def _robust_threshold(values: list[int], direction: str, sigma: float) -> float | None:
    if len(values) < 16:
        return None
    center = median(values)
    mad = median(abs(value - center) for value in values)
    spread = max(3.0, 1.4826 * mad)
    return center + sigma * spread if direction == "bright" else center - sigma * spread


def detect_aia304_candidates(
    pixels: bytes,
    width: int,
    height: int,
    *,
    center_x: float,
    center_y: float,
    radius: float,
    min_component_pixels: int = 5,
) -> DetectionResult:
    """Find bright off-limb and dark on-disk contrast candidates.

    Input is one byte per pixel (8-bit grayscale). Regions are selected by
    normalized distance from the supplied disk center. Thresholds use robust
    median/MAD statistics independently in the off-limb annulus and disk.
    """
    if width <= 0 or height <= 0 or len(pixels) != width * height:
        raise ValueError("Размеры изображения не соответствуют массиву пикселей.")
    if radius <= 0 or not (0 <= center_x < width and 0 <= center_y < height):
        raise ValueError("Некорректная геометрия солнечного диска.")
    if min_component_pixels < 1:
        raise ValueError("min_component_pixels должен быть положительным.")

    inner2, outer2, disk2 = (radius * 1.02) ** 2, (radius * 1.38) ** 2, (radius * 0.94) ** 2
    annulus = bytearray(width * height)
    disk = bytearray(width * height)
    bright_samples: list[int] = []
    dark_samples: list[int] = []
    for y in range(height):
        dy2 = (y - center_y) ** 2
        for x in range(width):
            index = y * width + x
            distance2 = (x - center_x) ** 2 + dy2
            if inner2 <= distance2 <= outer2:
                annulus[index] = 1
                bright_samples.append(pixels[index])
            elif distance2 <= disk2:
                disk[index] = 1
                dark_samples.append(pixels[index])

    bright_threshold = _robust_threshold(bright_samples, "bright", 4.0)
    dark_threshold = _robust_threshold(dark_samples, "dark", 3.5)

    bright = []
    if bright_threshold is not None:
        bright = _components(
            pixels, width, height,
            lambda i, value: bool(annulus[i]) and value >= bright_threshold,
            min_pixels=min_component_pixels, kind="prominence_candidate",
        )
        bright = [
            FeatureCandidate(
                item.kind, item.x, item.y, item.width, item.height, item.pixels,
                min(1.0, (median(
                    pixels[y * width + x]
                    for y in range(item.y, item.y + item.height)
                    for x in range(item.x, item.x + item.width)
                    if annulus[y * width + x]
                ) - bright_threshold) / max(1.0, 255.0 - bright_threshold)),
            )
            for item in bright
        ]

    dark = []
    if dark_threshold is not None:
        dark = _components(
            pixels, width, height,
            lambda i, value: bool(disk[i]) and value <= dark_threshold,
            min_pixels=min_component_pixels, kind="filament_candidate",
        )
        dark = [
            FeatureCandidate(
                item.kind, item.x, item.y, item.width, item.height, item.pixels,
                min(1.0, (dark_threshold - median(
                    pixels[y * width + x]
                    for y in range(item.y, item.y + item.height)
                    for x in range(item.x, item.x + item.width)
                    if disk[y * width + x]
                )) / max(1.0, dark_threshold)),
            )
            for item in dark
        ]

    return DetectionResult(tuple(bright), tuple(dark), bright_threshold, dark_threshold)
