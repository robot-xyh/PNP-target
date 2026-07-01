from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np

WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_B = WGS84_A * (1 - WGS84_F)
WGS84_E2 = (WGS84_A**2 - WGS84_B**2) / WGS84_A**2


@dataclass(frozen=True)
class ControlPoint:
    target_id: str
    pixel_x: float
    pixel_y: float
    lon: float
    lat: float
    height_m: float = 0.0
    region: str = ""


@dataclass(frozen=True)
class LocatedPoint:
    lat: float
    lon: float
    height_m: float


def geodetic_to_ecef(lat: float, lon: float, h: float) -> tuple[float, float, float]:
    lat_rad = math.radians(lat)
    lon_rad = math.radians(lon)
    sin_lat = math.sin(lat_rad)
    cos_lat = math.cos(lat_rad)
    sin_lon = math.sin(lon_rad)
    cos_lon = math.cos(lon_rad)

    n = WGS84_A / math.sqrt(1 - WGS84_E2 * sin_lat**2)
    x = (n + h) * cos_lat * cos_lon
    y = (n + h) * cos_lat * sin_lon
    z = (n * (1 - WGS84_E2) + h) * sin_lat
    return x, y, z


def ecef_to_geodetic(x: float, y: float, z: float) -> tuple[float, float, float]:
    lon_rad = math.atan2(y, x)
    p = math.sqrt(x**2 + y**2)
    theta = math.atan2(z * WGS84_A, p * WGS84_B)
    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)

    lat_rad = math.atan2(
        z + WGS84_E2 * WGS84_B * sin_theta**3,
        p - WGS84_E2 * WGS84_A * cos_theta**3,
    )
    for _ in range(3):
        sin_lat = math.sin(lat_rad)
        n = WGS84_A / math.sqrt(1 - WGS84_E2 * sin_lat**2)
        lat_rad = math.atan2(z + n * WGS84_E2 * sin_lat, p)

    lat = math.degrees(lat_rad)
    lon = math.degrees(lon_rad)
    n = WGS84_A / math.sqrt(1 - WGS84_E2 * math.sin(lat_rad) ** 2)
    h = p / math.cos(lat_rad) - n
    return lat, lon, h


def enu_to_ecef(
    lat0: float,
    lon0: float,
    h0: float,
    e: float,
    n: float,
    u: float,
) -> tuple[float, float, float]:
    lat0_rad = math.radians(lat0)
    lon0_rad = math.radians(lon0)
    x0, y0, z0 = geodetic_to_ecef(lat0, lon0, h0)

    sin_lat = math.sin(lat0_rad)
    cos_lat = math.cos(lat0_rad)
    sin_lon = math.sin(lon0_rad)
    cos_lon = math.cos(lon0_rad)

    dx = -sin_lon * e - sin_lat * cos_lon * n + cos_lat * cos_lon * u
    dy = cos_lon * e - sin_lat * sin_lon * n + cos_lat * sin_lon * u
    dz = cos_lat * n + sin_lat * u
    return x0 + dx, y0 + dy, z0 + dz


def ecef_to_enu(
    lat0: float,
    lon0: float,
    h0: float,
    x: float,
    y: float,
    z: float,
) -> tuple[float, float, float]:
    lat0_rad = math.radians(lat0)
    lon0_rad = math.radians(lon0)
    x0, y0, z0 = geodetic_to_ecef(lat0, lon0, h0)

    dx = x - x0
    dy = y - y0
    dz = z - z0

    sin_lat = math.sin(lat0_rad)
    cos_lat = math.cos(lat0_rad)
    sin_lon = math.sin(lon0_rad)
    cos_lon = math.cos(lon0_rad)

    e = -sin_lon * dx + cos_lon * dy
    n = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    u = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    return e, n, u


def _normalize_points(points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    centroid = np.mean(points, axis=0)
    shifted = points - centroid
    mean_dist = np.mean(np.linalg.norm(shifted, axis=1))
    if mean_dist < 1e-12:
        raise ValueError("point set is degenerate")

    scale = math.sqrt(2.0) / mean_dist
    transform = np.array(
        [
            [scale, 0.0, -scale * centroid[0]],
            [0.0, scale, -scale * centroid[1]],
            [0.0, 0.0, 1.0],
        ]
    )
    points_h = np.column_stack([points, np.ones(len(points))])
    normalized = (transform @ points_h.T).T
    return normalized[:, :2], transform


def fit_homography(src_points: Sequence[Sequence[float]], dst_points: Sequence[Sequence[float]]) -> np.ndarray:
    src = np.asarray(src_points, dtype=float)
    dst = np.asarray(dst_points, dtype=float)
    if src.ndim != 2 or dst.ndim != 2 or src.shape[1] != 2 or dst.shape[1] != 2:
        raise ValueError("source and destination points must have shape (N, 2)")
    if len(src) != len(dst):
        raise ValueError("source and destination point counts must match")
    if len(src) < 4:
        raise ValueError("at least four control points are required")

    src_norm, src_t = _normalize_points(src)
    dst_norm, dst_t = _normalize_points(dst)
    rows = []
    for (x, y), (X, Y) in zip(src_norm, dst_norm):
        rows.append([-x, -y, -1.0, 0.0, 0.0, 0.0, x * X, y * X, X])
        rows.append([0.0, 0.0, 0.0, -x, -y, -1.0, x * Y, y * Y, Y])
    A = np.asarray(rows, dtype=float)
    if np.linalg.matrix_rank(A) < 8:
        raise ValueError("control point layout is degenerate")

    _, _, vh = np.linalg.svd(A)
    h = vh[-1].reshape(3, 3)
    H = np.linalg.inv(dst_t) @ h @ src_t
    if abs(H[2, 2]) < 1e-12:
        raise ValueError("homography normalization failed")
    return H / H[2, 2]


def apply_homography(H: np.ndarray, point: Sequence[float]) -> tuple[float, float]:
    pixel = np.asarray(point, dtype=float)
    if pixel.shape != (2,):
        raise ValueError("pixel point must have exactly two values")
    mapped = H @ np.array([pixel[0], pixel[1], 1.0])
    if abs(mapped[2]) < 1e-12:
        raise ValueError("homography produced invalid coordinates")
    return float(mapped[0] / mapped[2]), float(mapped[1] / mapped[2])


class PixelGeoLocator:
    def __init__(
        self,
        origin_lat: float,
        origin_lon: float,
        origin_height_m: float,
        homography: np.ndarray,
        default_height_m: float = 0.0,
    ) -> None:
        self.origin_lat = origin_lat
        self.origin_lon = origin_lon
        self.origin_height_m = origin_height_m
        self.homography = np.asarray(homography, dtype=float)
        self.default_height_m = default_height_m

    @classmethod
    def from_targets(cls, targets: Sequence[ControlPoint]) -> "PixelGeoLocator":
        if len(targets) < 4:
            raise ValueError("at least four targets are required")

        origin_lat = sum(target.lat for target in targets) / len(targets)
        origin_lon = sum(target.lon for target in targets) / len(targets)
        origin_height_m = sum(target.height_m for target in targets) / len(targets)
        default_height_m = origin_height_m

        pixels = []
        en_points = []
        for target in targets:
            pixels.append((target.pixel_x, target.pixel_y))
            ecef = geodetic_to_ecef(target.lat, target.lon, target.height_m)
            e, n, _ = ecef_to_enu(origin_lat, origin_lon, origin_height_m, *ecef)
            en_points.append((e, n))

        H = fit_homography(pixels, en_points)
        return cls(origin_lat, origin_lon, origin_height_m, H, default_height_m)

    def locate_pixel(self, x: float, y: float, height_m: float | None = None) -> LocatedPoint:
        target_height_m = self.default_height_m if height_m is None else height_m
        e, n = apply_homography(self.homography, (x, y))
        u = target_height_m - self.origin_height_m
        ecef = enu_to_ecef(self.origin_lat, self.origin_lon, self.origin_height_m, e, n, u)
        lat, lon, h = ecef_to_geodetic(*ecef)
        return LocatedPoint(lat=lat, lon=lon, height_m=h)

    def to_dict(self) -> dict[str, object]:
        return {
            "origin_lat": self.origin_lat,
            "origin_lon": self.origin_lon,
            "origin_height_m": self.origin_height_m,
            "default_height_m": self.default_height_m,
            "homography": self.homography.tolist(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "PixelGeoLocator":
        return cls(
            origin_lat=float(data["origin_lat"]),
            origin_lon=float(data["origin_lon"]),
            origin_height_m=float(data["origin_height_m"]),
            default_height_m=float(data.get("default_height_m", 0.0)),
            homography=np.asarray(data["homography"], dtype=float),
        )


def target_errors(locator: PixelGeoLocator, targets: Sequence[ControlPoint]) -> list[dict[str, float | str]]:
    rows: list[dict[str, float | str]] = []
    for target in targets:
        predicted = locator.locate_pixel(target.pixel_x, target.pixel_y, target.height_m)
        lat_err_m = abs(predicted.lat - target.lat) * 111000
        lon_err_m = abs(predicted.lon - target.lon) * 111000 * math.cos(math.radians(target.lat))
        rows.append(
            {
                "target_id": target.target_id,
                "region": target.region,
                "pred_lat": predicted.lat,
                "pred_lon": predicted.lon,
                "lat_error_m": lat_err_m,
                "lon_error_m": lon_err_m,
                "plane_error_m": math.hypot(lat_err_m, lon_err_m),
            }
        )
    return rows
