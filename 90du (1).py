from __future__ import annotations

import math
from typing import Sequence

import numpy as np

WGS84_A = 6378137.0
WGS84_F = 1 / 298.257223563
WGS84_B = WGS84_A * (1 - WGS84_F)
WGS84_E2 = (WGS84_A**2 - WGS84_B**2) / WGS84_A**2


def geodetic_to_ecef(lat: float, lon: float, h: float) -> tuple[float, float, float]:
    """Convert geodetic coordinates to ECEF."""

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
    """Convert ECEF coordinates to geodetic coordinates."""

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
    """Convert local ENU coordinates to ECEF."""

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
    """Convert ECEF coordinates to local ENU."""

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


def _as_point_array(points: Sequence[Sequence[float]], name: str) -> np.ndarray:
    arr = np.asarray(points, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError(f"{name} must be an array with shape (N, 2)")
    return arr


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


def _fit_homography(src_points: np.ndarray, dst_points: np.ndarray) -> np.ndarray:
    if len(src_points) != len(dst_points):
        raise ValueError("source and destination point counts must match")
    if len(src_points) < 4:
        raise ValueError("at least four correspondences are required")

    src_norm, src_t = _normalize_points(src_points)
    dst_norm, dst_t = _normalize_points(dst_points)

    rows = []
    for (x, y), (X, Y) in zip(src_norm, dst_norm):
        rows.append([-x, -y, -1.0, 0.0, 0.0, 0.0, x * X, y * X, X])
        rows.append([0.0, 0.0, 0.0, -x, -y, -1.0, x * Y, y * Y, Y])
    A = np.asarray(rows, dtype=float)
    if np.linalg.matrix_rank(A) < 8:
        raise ValueError("point configuration is degenerate")

    _, _, vh = np.linalg.svd(A)
    h = vh[-1].reshape(3, 3)
    H = np.linalg.inv(dst_t) @ h @ src_t
    if abs(H[2, 2]) < 1e-12:
        raise ValueError("homography normalization failed")
    return H / H[2, 2]


def _apply_homography(H: np.ndarray, points: np.ndarray) -> np.ndarray:
    points = np.asarray(points, dtype=float)
    single_point = points.ndim == 1
    if single_point:
        points = points.reshape(1, 2)

    points_h = np.column_stack([points, np.ones(len(points))])
    mapped = (H @ points_h.T).T
    denom = mapped[:, 2:3]
    if np.any(np.abs(denom) < 1e-12):
        raise ValueError("homography produced invalid coordinates")

    result = mapped[:, :2] / denom
    return result[0] if single_point else result


def _leave_one_out_errors(pixels: np.ndarray, en_points: np.ndarray) -> np.ndarray:
    if len(pixels) < 5:
        return np.array([], dtype=float)

    errors = []
    for holdout in range(len(pixels)):
        mask = np.ones(len(pixels), dtype=bool)
        mask[holdout] = False
        H_i = _fit_homography(pixels[mask], en_points[mask])
        pred = _apply_homography(H_i, pixels[holdout])
        errors.append(float(np.linalg.norm(pred - en_points[holdout])))
    return np.asarray(errors, dtype=float)


def camera_calibration(
    drone_lat: float,
    drone_lon: float,
    drone_h: float,
    gimbal_pitch: float,
    target_pixels: Sequence[Sequence[float]],
    target_geodetics: Sequence[Sequence[float]],
    image_width: int = 1000,
    image_height: int = 800,
):
    """Fit a pixel-to-ground-plane homography from control points."""

    del gimbal_pitch

    pixels = _as_point_array(target_pixels, "target_pixels")
    if len(pixels) != len(target_geodetics):
        raise ValueError("target_pixels and target_geodetics must have the same length")
    if len(pixels) < 4:
        raise ValueError("at least four target points are required")

    target_enu = []
    for lat, lon, h in target_geodetics:
        e, n, u = ecef_to_enu(drone_lat, drone_lon, drone_h, *geodetic_to_ecef(lat, lon, h))
        target_enu.append((e, n, u))
    target_enu = np.asarray(target_enu, dtype=float)
    target_en = target_enu[:, :2]

    if np.any(
        (pixels[:, 0] < 0)
        | (pixels[:, 0] > image_width)
        | (pixels[:, 1] < 0)
        | (pixels[:, 1] > image_height)
    ):
        print("警告：存在超出图像范围的靶点像素，检查输入数据")

    plane_u = target_enu[:, 2]
    if np.ptp(plane_u) > 0.5:
        print("警告：靶点高程离散较大，平面单应性模型的精度会下降")

    H = _fit_homography(pixels, target_en)
    predicted_en = _apply_homography(H, pixels)
    reproj_errors = np.linalg.norm(predicted_en - target_en, axis=1)
    avg_reproj_error = float(np.mean(reproj_errors))
    max_reproj_error = float(np.max(reproj_errors))
    loo_errors = _leave_one_out_errors(pixels, target_en)

    print(f"使用{len(pixels)}/{len(target_geodetics)}个控制点进行平面标定")
    print(f"平均地面误差: {avg_reproj_error:.4f}米")
    print(f"最大地面误差: {max_reproj_error:.4f}米")
    if len(loo_errors):
        print(
            f"留一法误差: mean={np.mean(loo_errors):.4f}米, "
            f"max={np.max(loo_errors):.4f}米"
        )
    print(f"平面U均值: {np.mean(plane_u):.3f}米, 离散度: {np.ptp(plane_u):.3f}米")
    print("说明：当前模型只拟合像素到地面平面 EN 的映射，不再估计外参。")

    valid_indices = list(range(len(pixels)))
    scale_factor = 1.0
    extrinsics = np.zeros(6, dtype=float)
    return H, avg_reproj_error, valid_indices, scale_factor, extrinsics


def pixel_to_geodetic(
    drone_lat: float,
    drone_lon: float,
    drone_h: float,
    gimbal_pitch: float,
    H: np.ndarray,
    pixel: Sequence[float],
    scale_factor: float,
    extrinsics: Sequence[float],
    target_height: float = 0,
):
    """Convert a pixel coordinate to geodetic coordinates on the calibrated plane."""

    del gimbal_pitch, scale_factor, extrinsics

    pixel_arr = np.asarray(pixel, dtype=float)
    if pixel_arr.shape != (2,):
        raise ValueError("pixel must contain exactly two values")

    e, n = _apply_homography(H, pixel_arr)
    u_rel = float(target_height - drone_h)
    x, y, z = enu_to_ecef(drone_lat, drone_lon, drone_h, float(e), float(n), u_rel)
    lat, lon, h = ecef_to_geodetic(x, y, z)
    return lat, lon, h


if __name__ == "__main__":
    # 无人机参数
    drone_lat = 32.7357012
    drone_lon = 113.784776
    drone_h = 25.0
    gimbal_pitch = 90.0
    image_width, image_height = 5472, 3648

    # 8个控制点
    target_pixels = [
        (1291, 1361),
        (1888, 2115),
        (2486, 2894),
        (3159, 2393),
        (3294, 1835),
        (3323, 1055),
        (2719, 249),
        (1965, 846),
    ]

    target_geodetics = [
        (32.7357427, 113.7848394, 0),
        (32.7357423, 113.7847905, 0),
        (32.7357409, 113.7847404, 0),
        (32.7357049, 113.7847406, 0),
        (32.7356640, 113.7847403, 0),
        (32.7356651, 113.7847895, 0),
        (32.7356655, 113.7848398, 0),
        (32.7357060, 113.7848395, 0),
    ]

    H, avg_reproj_error, valid_indices, scale_factor, extrinsics = camera_calibration(
        drone_lat,
        drone_lon,
        drone_h,
        gimbal_pitch,
        target_pixels,
        target_geodetics,
        image_width,
        image_height,
    )

    print("\n靶点验证结果：")
    for idx in valid_indices:
        pixel = target_pixels[idx]
        true_lat, true_lon, true_h = target_geodetics[idx]
        calc_lat, calc_lon, calc_h = pixel_to_geodetic(
            drone_lat,
            drone_lon,
            drone_h,
            gimbal_pitch,
            H,
            pixel,
            scale_factor,
            extrinsics,
            true_h,
        )
        lat_err = abs(calc_lat - true_lat) * 111000
        lon_err = abs(calc_lon - true_lon) * 111000 * math.cos(math.radians(true_lat))
        h_err = abs(calc_h - true_h)
        print(
            f"靶点{idx + 1} (像素{pixel}): "
            f"纬度误差{lat_err:.2f}m, 经度误差{lon_err:.2f}m, 高度误差{h_err:.2f}m"
        )

    test_pixel = (500, 400)
    lat, lon, h = pixel_to_geodetic(
        drone_lat,
        drone_lon,
        drone_h,
        gimbal_pitch,
        H,
        test_pixel,
        scale_factor,
        extrinsics,
        0,
    )
    print(f"\n测试点(像素{test_pixel})坐标：纬度{lat:.8f}°, 经度{lon:.8f}°, 高度{h:.2f}m")
