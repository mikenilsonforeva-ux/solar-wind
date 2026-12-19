"""Experimental feature candidates in SDO/AIA grayscale images.

This is a contrast-based screening aid, not a calibrated solar-feature classifier.
Disk geometry must be supplied by the caller; no WCS or limb is inferred here.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from statistics import median
from typing import Callable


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
    predicate: Callable[[int, int], bool],
    *,
    min_pixels: int,
    kind: str,
    threshold: float,
    direction: str,
) -> list[FeatureCandidate]:
    """Extract 8-connected regions and score only pixels in each region."""
    visited = bytearray(width * height)
    found: list[FeatureCandidate] = []

    for index, value in enumerate(pixels):
        if visited[index] or not predicate(index, value):
            continue

        visited[index] = 1
        stack = [index]
        component_values: list[int] = []
        min_x = max_x = index % width
        min_y = max_y = index // width

        while stack:
            current = stack.pop()
            x, y = current % width, current // width
            component_values.append(pixels[current])
            min_x, max_x = min(min_x, x), max(max_x, x)
            min_y, max_y = min(min_y, y), max(max_y, y)

            for ny in range(max(0, y - 1), min(height, y + 2)):
                row = ny * width
                for nx in range(max(0, x - 1), min(width, x + 2)):
                    neighbour = row + nx
                    if (
                        not visited[neighbour]
                        and predicate(neighbour, pixels[neighbour])
                    ):
                        visited[neighbour] = 1
                        stack.append(neighbour)

        count = len(component_values)
        if count < min_pixels:
            continue

        component_level = median(component_values)
        if direction == "bright":
            confidence = (component_level - threshold) / max(
                1.0, 255.0 - threshold
            )
        else:
            confidence = (threshold - component_level) / max(1.0, threshold)

        found.append(FeatureCandidate(
            kind=kind,
            x=min_x,
            y=min_y,
            width=max_x - min_x + 1,
            height=max_y - min_y + 1,
            pixels=count,
            confidence=max(0.0, min(1.0, confidence)),
        ))

    return found


def _robust_threshold(
    values: list[int], direction: str, sigma: float
) -> float | None:
    if len(values) < 16:
        return None
    center = median(values)
    mad = median(abs(value - center) for value in values)
    # JPEG quantization and nearly uniform regions can produce MAD=0.
    # A three-level floor avoids treating tiny compression variations as signal.
    spread = max(3.0, 1.4826 * mad)
    if direction == "bright":
        return center + sigma * spread
    return center - sigma * spread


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

    Candidate confidence is a normalized intensity distance from the relevant
    threshold. It is not a probability that the structure is a prominence or
    filament.
    """
    if width <= 0 or height <= 0 or len(pixels) != width * height:
        raise ValueError("Размеры изображения не соответствуют массиву пикселей.")
    if not all(isfinite(value) for value in (center_x, center_y, radius)):
        raise ValueError("Геометрия солнечного диска должна быть конечной.")
    if radius <= 0 or not (0 <= center_x < width and 0 <= center_y < height):
        raise ValueError("Некорректная геометрия солнечного диска.")
    if min_component_pixels < 1:
        raise ValueError("min_component_pixels должен быть положительным.")

    inner2 = (radius * 1.02) ** 2
    outer2 = (radius * 1.38) ** 2
    disk2 = (radius * 0.94) ** 2

    annulus = bytearray(width * height)
    disk = bytearray(width * height)
    bright_samples: list[int] = []
    dark_samples: list[int] = []

    for y in range(height):
        dy2 = (y - center_y) ** 2
        row = y * width
        for x in range(width):
            index = row + x
            distance2 = (x - center_x) ** 2 + dy2
            value = pixels[index]
            if inner2 <= distance2 <= outer2:
                annulus[index] = 1
                bright_samples.append(value)
            elif distance2 <= disk2:
                disk[index] = 1
                dark_samples.append(value)

    bright_threshold = _robust_threshold(bright_samples, "bright", 4.0)
    dark_threshold = _robust_threshold(dark_samples, "dark", 3.5)

    bright: list[FeatureCandidate] = []
    if bright_threshold is not None:
        bright = _components(
            pixels,
            width,
            height,
            lambda index, value: bool(annulus[index]) and value >= bright_threshold,
            min_pixels=min_component_pixels,
            kind="prominence_candidate",
            threshold=bright_threshold,
            direction="bright",
        )

    dark: list[FeatureCandidate] = []
    if dark_threshold is not None:
        dark = _components(
            pixels,
            width,
            height,
            lambda index, value: bool(disk[index]) and value <= dark_threshold,
            min_pixels=min_component_pixels,
            kind="filament_candidate",
            threshold=dark_threshold,
            direction="dark",
        )

    return DetectionResult(
        tuple(bright), tuple(dark), bright_threshold, dark_threshold
    )
