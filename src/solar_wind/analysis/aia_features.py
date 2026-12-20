"""Experimental feature candidates in SDO/AIA grayscale images.

This is a contrast-based screening aid, not a calibrated solar-feature classifier.
Disk geometry must be supplied by the caller; no WCS or limb is inferred here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import atan2, isfinite, pi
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
    pixel_indices: tuple[int, ...] = ()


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
    center_x: float | None = None,
    center_y: float | None = None,
    radius: float | None = None,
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
        component_indices: list[int] = []
        min_x = max_x = index % width
        min_y = max_y = index // width

        while stack:
            current = stack.pop()
            x, y = current % width, current // width
            component_values.append(pixels[current])
            component_indices.append(current)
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
        # Ignore crop-edge components, which are often image-boundary artifacts.
        if (
            count < min_pixels
            or min_x == 0 or min_y == 0
            or max_x == width - 1 or max_y == height - 1
        ):
            continue

        # Large structures running along the limb are usually diffuse coronal
        # background, not localized prominence candidates. Compare their
        # radial and tangential extents in the local polar frame.
        if (
            direction == "bright"
            and center_x is not None
            and center_y is not None
            and radius is not None
            and count >= max(min_pixels, 20)
        ):
            mean_x = sum(i % width for i in component_indices) / count
            mean_y = sum(i // width for i in component_indices) / count
            dx, dy = mean_x - center_x, mean_y - center_y
            distance = max(1e-6, (dx * dx + dy * dy) ** 0.5)
            radial_x, radial_y = dx / distance, dy / distance
            radial_values = [
                ((i % width) - mean_x) * radial_x
                + ((i // width) - mean_y) * radial_y
                for i in component_indices
            ]
            tangent_values = [
                -((i % width) - mean_x) * radial_y
                + ((i // width) - mean_y) * radial_x
                for i in component_indices
            ]
            radial_span = max(radial_values) - min(radial_values)
            tangent_span = max(tangent_values) - min(tangent_values)
            if (
                tangent_span > max(radius * 0.12, radial_span * 1.8)
                and tangent_span > radius * 0.20
            ):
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
            pixel_indices=tuple(component_indices),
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
    bright_threshold_override: float | None = None,
    dark_threshold_override: float | None = None,
) -> DetectionResult:
    """Find bright off-limb and dark on-disk contrast candidates.

    Input is one byte per pixel (8-bit grayscale). Regions are selected by
    normalized distance from the supplied disk center. Radial median
    backgrounds compensate for broad brightness gradients; the inner 6% beyond
    the photospheric radius is excluded to avoid treating the bright 304 Å limb
    halo as off-limb structure; robust median/MAD
    thresholds are applied to positive contrast in each region. Large
    tangential limb arcs are excluded from the prominence list because they
    are more consistent with diffuse limb glow than localized structures.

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

    inner2 = (radius * 1.06) ** 2
    outer2 = (radius * 1.38) ** 2
    disk2 = (radius * 0.94) ** 2

    annulus = bytearray(width * height)
    disk = bytearray(width * height)
    radial_bands = 8
    angular_sectors = 72
    bright_bins: list[list[int]] = [
        [] for _ in range(radial_bands * angular_sectors)
    ]
    dark_bins: list[list[int]] = [
        [] for _ in range(radial_bands * angular_sectors)
    ]
    radial_bright_bins: list[list[int]] = [[] for _ in range(radial_bands)]
    radial_dark_bins: list[list[int]] = [[] for _ in range(radial_bands)]
    bright_bin_index = [-1] * (width * height)
    dark_bin_index = [-1] * (width * height)

    for y in range(height):
        dy = y - center_y
        dy2 = dy * dy
        row = y * width
        for x in range(width):
            index = row + x
            dx = x - center_x
            distance2 = dx * dx + dy2
            distance = distance2 ** 0.5
            if inner2 <= distance2 <= outer2:
                annulus[index] = 1
                fraction = (distance / radius - 1.06) / 0.32
                radial_band = min(
                    radial_bands - 1,
                    max(0, int(fraction * radial_bands)),
                )
                angle = (atan2(dy, dx) + pi) / (2.0 * pi)
                sector = min(
                    angular_sectors - 1,
                    max(0, int(angle * angular_sectors)),
                )
                bin_index = radial_band * angular_sectors + sector
                bright_bin_index[index] = bin_index
                bright_bins[bin_index].append(pixels[index])
                radial_bright_bins[radial_band].append(pixels[index])
            elif distance2 <= disk2:
                disk[index] = 1
                fraction = distance / (radius * 0.94)
                radial_band = min(
                    radial_bands - 1,
                    max(0, int(fraction * radial_bands)),
                )
                angle = (atan2(dy, dx) + pi) / (2.0 * pi)
                sector = min(
                    angular_sectors - 1,
                    max(0, int(angle * angular_sectors)),
                )
                bin_index = radial_band * angular_sectors + sector
                dark_bin_index[index] = bin_index
                dark_bins[bin_index].append(pixels[index])
                radial_dark_bins[radial_band].append(pixels[index])

    def backgrounds(
        bins: list[list[int]],
        radial_bins: list[list[int]],
    ) -> list[float]:
        radial_fallback = [
            float(median(group)) if group else 0.0
            for group in radial_bins
        ]
        result: list[float] = []
        for index, group in enumerate(bins):
            radial_band = index // angular_sectors
            # Local angular/radial background suppresses broad limb glow.
            # Sparse sectors fall back to the corresponding radial median.
            result.append(
                float(median(group))
                if len(group) >= 16
                else radial_fallback[radial_band]
            )
        return result

    bright_bg = backgrounds(bright_bins, radial_bright_bins)
    dark_bg = backgrounds(dark_bins, radial_dark_bins)
    bright_residual = bytearray(width * height)
    dark_residual = bytearray(width * height)
    for index, value in enumerate(pixels):
        if annulus[index]:
            bright_residual[index] = max(
                0,
                min(255, round(
                    128 + value - bright_bg[bright_bin_index[index]]
                )),
            )
        elif disk[index]:
            dark_residual[index] = max(
                0,
                min(255, round(
                    128 + dark_bg[dark_bin_index[index]] - value
                )),
            )

    bright_samples = [bright_residual[i] for i, selected in enumerate(annulus) if selected]
    dark_samples = [dark_residual[i] for i, selected in enumerate(disk) if selected]
    bright_threshold = (
        float(bright_threshold_override)
        if bright_threshold_override is not None
        else _robust_threshold(bright_samples, "bright", 5.5)
    )
    dark_threshold = (
        float(dark_threshold_override)
        if dark_threshold_override is not None
        else _robust_threshold(dark_samples, "bright", 4.5)
    )
    if bright_threshold is not None and (
        not isfinite(bright_threshold) or not 0 <= bright_threshold <= 255
    ):
        raise ValueError("bright_threshold_override должен быть конечным числом от 0 до 255.")
    if dark_threshold is not None and (
        not isfinite(dark_threshold) or not 0 <= dark_threshold <= 255
    ):
        raise ValueError("dark_threshold_override должен быть конечным числом от 0 до 255.")

    bright: list[FeatureCandidate] = []
    if bright_threshold is not None:
        bright = _components(
            bytes(bright_residual),
            width,
            height,
            lambda index, value: bool(annulus[index]) and value >= bright_threshold,
            min_pixels=min_component_pixels,
            kind="prominence_candidate",
            threshold=bright_threshold,
            direction="bright",
            center_x=center_x,
            center_y=center_y,
            radius=radius,
        )

    dark: list[FeatureCandidate] = []
    if dark_threshold is not None:
        dark = _components(
            bytes(dark_residual),
            width,
            height,
            lambda index, value: bool(disk[index]) and value >= dark_threshold,
            min_pixels=min_component_pixels,
            kind="filament_candidate",
            threshold=dark_threshold,
            direction="bright",
        )

    return DetectionResult(
        tuple(bright), tuple(dark), bright_threshold, dark_threshold
    )
