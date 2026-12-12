from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple


CELLULAR_PATHOMICS_VERSION = "classical_tile_morphometry_v1"
CELLULAR_PATHOMICS_FEATURE_COLUMNS = (
    "he_cellular_tiles_analyzed",
    "he_cellular_tissue_pixels",
    "he_cellular_nuclei_count_proxy",
    "he_cellular_nuclei_density_per_megapixel_proxy",
    "he_cellular_nuclear_area_mean_px",
    "he_cellular_nuclear_area_std_px",
    "he_cellular_nuclear_area_p10_px",
    "he_cellular_nuclear_area_p90_px",
    "he_cellular_nuclear_eccentricity_mean",
    "he_cellular_nuclear_eccentricity_std",
    "he_cellular_nuclear_circularity_mean",
    "he_cellular_nuclear_circularity_std",
    "he_cellular_nuclear_hematoxylin_mean",
    "he_cellular_nuclear_hematoxylin_std",
    "he_cellular_small_round_nuclei_fraction_proxy",
    "he_cellular_large_irregular_nuclei_fraction_proxy",
    "he_cellular_lumen_count_proxy",
    "he_cellular_lumen_density_per_megapixel_proxy",
    "he_cellular_lumen_area_fraction_proxy",
    "he_cellular_lumen_area_mean_px_proxy",
)


def _hed_image(rgb):
    import numpy as np

    optical_density = -np.log((np.asarray(rgb, dtype=float) + 1.0) / 256.0)
    hed_from_rgb = np.asarray(
        [
            [1.87798274, -1.00767869, -0.55611582],
            [-0.06590806, 1.13473037, -0.13552180],
            [-0.60190736, -0.48041419, 1.57358807],
        ],
        dtype=float,
    )
    return np.maximum(optical_density.reshape(-1, 3).dot(hed_from_rgb), 0.0).reshape(
        optical_density.shape
    )


def _component_measurements(mask, intensity) -> List[Dict[str, float]]:
    import numpy as np
    from scipy import ndimage

    labels, count = ndimage.label(mask)
    slices = ndimage.find_objects(labels)
    rows: List[Dict[str, float]] = []
    for label_index in range(1, count + 1):
        location = slices[label_index - 1]
        if location is None:
            continue
        component = labels[location] == label_index
        area = int(component.sum())
        if area < 5 or area > 2500:
            continue
        coordinates = np.argwhere(component)
        if len(coordinates) < 3:
            continue
        centered = coordinates.astype(float) - coordinates.mean(axis=0, keepdims=True)
        covariance = np.cov(centered, rowvar=False)
        eigenvalues = np.sort(np.maximum(np.linalg.eigvalsh(covariance), 0.0))[::-1]
        eccentricity = 0.0
        if len(eigenvalues) >= 2 and eigenvalues[0] > 1e-8:
            eccentricity = math.sqrt(max(0.0, 1.0 - float(eigenvalues[1] / eigenvalues[0])))
        eroded = ndimage.binary_erosion(component)
        perimeter = float((component & ~eroded).sum())
        circularity = 4.0 * math.pi * float(area) / max(perimeter * perimeter, 1.0)
        local_intensity = np.asarray(intensity[location], dtype=float)[component]
        rows.append(
            {
                "area": float(area),
                "eccentricity": float(min(1.0, max(0.0, eccentricity))),
                "circularity": float(min(1.0, max(0.0, circularity))),
                "hematoxylin": float(local_intensity.mean()),
            }
        )
    return rows


def _tile_measurements(image) -> Tuple[List[Dict[str, float]], List[float], int]:
    import numpy as np
    from scipy import ndimage

    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    maximum = rgb.max(axis=2).astype(float)
    minimum = rgb.min(axis=2).astype(float)
    saturation = np.divide(maximum - minimum, np.maximum(maximum, 1.0))
    brightness = rgb.mean(axis=2)
    tissue = (saturation > 0.06) & (brightness < 238.0) & (brightness > 20.0)
    tissue = ndimage.binary_opening(tissue, structure=np.ones((3, 3), dtype=bool))
    tissue = ndimage.binary_closing(tissue, structure=np.ones((5, 5), dtype=bool))
    tissue_pixels = int(tissue.sum())
    if tissue_pixels < 256:
        return [], [], tissue_pixels
    hematoxylin = _hed_image(rgb)[:, :, 0]
    values = hematoxylin[tissue]
    threshold = float(np.percentile(values, 78.0))
    # Strict comparison matters for flat stain backgrounds: using ``>=`` at
    # the percentile plateau would label the complete tissue field as one
    # giant component and discard every true dark nucleus with it.
    nuclei = tissue & (hematoxylin > threshold)
    nuclei = ndimage.binary_opening(nuclei, structure=np.ones((2, 2), dtype=bool))
    nuclei = ndimage.binary_closing(nuclei, structure=np.ones((2, 2), dtype=bool))
    components = _component_measurements(nuclei, hematoxylin)

    filled_tissue = ndimage.binary_fill_holes(tissue)
    lumen_mask = filled_tissue & ~tissue & (brightness > 185.0)
    lumen_labels, lumen_count = ndimage.label(lumen_mask)
    lumen_areas: List[float] = []
    for index in range(1, lumen_count + 1):
        area = int((lumen_labels == index).sum())
        if 20 <= area <= int(0.2 * max(1, tissue_pixels)):
            lumen_areas.append(float(area))
    return components, lumen_areas, tissue_pixels


def extract_cellular_pathomics_row(
    patient_id: str,
    slide_path: Path,
    embedding_path: Path,
    pathology_config: Mapping[str, object],
    max_tiles: int = 32,
) -> Dict[str, object]:
    """Compute classical high-resolution morphometry proxies from sampled tiles.

    The output is intentionally pixel-scale and uses ``*_proxy`` names.  It is
    not a learned cell classifier and cannot be reported as TIL density, TSR or
    diagnostic nuclear grading without a validated segmentation model, MPP and
    pathologist review.
    """

    import numpy as np

    from medradiomics.models.pathology.wsi_foundation import SlideReader, choose_level

    with np.load(str(embedding_path), allow_pickle=False) as package:
        if "coordinates" not in package:
            raise ValueError("Tile embedding package does not contain coordinates.")
        coordinates = np.asarray(package["coordinates"], dtype=np.int64)
    if coordinates.ndim != 2 or coordinates.shape[1] != 2 or len(coordinates) == 0:
        raise ValueError("Tile coordinates are invalid.")
    if len(coordinates) > max(1, int(max_tiles)):
        indices = np.linspace(0, len(coordinates) - 1, num=max(1, int(max_tiles)), dtype=int)
        coordinates = coordinates[indices]

    tile_size = int(pathology_config.get("tileSize", 224) or 224)
    target_magnification = float(pathology_config.get("targetMagnification", 20) or 20)
    reader = SlideReader(slide_path)
    components: List[Dict[str, float]] = []
    lumen_areas: List[float] = []
    tissue_pixels = 0
    analyzed = 0
    try:
        level, level_size, _target_downsample = choose_level(
            reader,
            target_magnification,
            tile_size,
        )
        for x, y in coordinates:
            image = reader.read_tile(int(x), int(y), level, level_size, tile_size)
            tile_components, tile_lumens, tile_tissue = _tile_measurements(image)
            if tile_tissue < 256:
                continue
            analyzed += 1
            tissue_pixels += int(tile_tissue)
            components.extend(tile_components)
            lumen_areas.extend(tile_lumens)
    finally:
        reader.close()
    if analyzed == 0 or tissue_pixels <= 0:
        raise ValueError("No sampled tile contained enough tissue for cellular pathomics.")

    areas = np.asarray([row["area"] for row in components], dtype=float)
    eccentricities = np.asarray([row["eccentricity"] for row in components], dtype=float)
    circularities = np.asarray([row["circularity"] for row in components], dtype=float)
    hematoxylin = np.asarray([row["hematoxylin"] for row in components], dtype=float)
    if len(areas):
        area_p10, area_p90 = np.percentile(areas, [10, 90])
        small_round = (areas <= np.percentile(areas, 40)) & (circularities >= 0.62)
        large_irregular = (areas >= np.percentile(areas, 75)) & (
            (eccentricities >= 0.72) | (circularities <= 0.38)
        )
    else:
        area_p10 = area_p90 = 0.0
        small_round = np.asarray([], dtype=bool)
        large_irregular = np.asarray([], dtype=bool)
    lumen_values = np.asarray(lumen_areas, dtype=float)
    values: Sequence[float] = (
        float(analyzed),
        float(tissue_pixels),
        float(len(components)),
        float(len(components)) / max(float(tissue_pixels) / 1_000_000.0, 1e-9),
        float(areas.mean()) if len(areas) else 0.0,
        float(areas.std()) if len(areas) else 0.0,
        float(area_p10),
        float(area_p90),
        float(eccentricities.mean()) if len(eccentricities) else 0.0,
        float(eccentricities.std()) if len(eccentricities) else 0.0,
        float(circularities.mean()) if len(circularities) else 0.0,
        float(circularities.std()) if len(circularities) else 0.0,
        float(hematoxylin.mean()) if len(hematoxylin) else 0.0,
        float(hematoxylin.std()) if len(hematoxylin) else 0.0,
        float(small_round.mean()) if len(small_round) else 0.0,
        float(large_irregular.mean()) if len(large_irregular) else 0.0,
        float(len(lumen_values)),
        float(len(lumen_values)) / max(float(tissue_pixels) / 1_000_000.0, 1e-9),
        float(lumen_values.sum()) / max(float(tissue_pixels), 1.0),
        float(lumen_values.mean()) if len(lumen_values) else 0.0,
    )
    if len(values) != len(CELLULAR_PATHOMICS_FEATURE_COLUMNS):
        raise ValueError("Cellular pathomics feature contract is inconsistent.")
    if not np.isfinite(np.asarray(values, dtype=float)).all():
        raise ValueError("Cellular pathomics contains NaN or Inf.")
    return {
        "ID": str(patient_id),
        **dict(zip(CELLULAR_PATHOMICS_FEATURE_COLUMNS, values)),
    }


__all__ = [
    "CELLULAR_PATHOMICS_FEATURE_COLUMNS",
    "CELLULAR_PATHOMICS_VERSION",
    "extract_cellular_pathomics_row",
]
