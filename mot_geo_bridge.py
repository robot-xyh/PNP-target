#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Iterable

import numpy as np

from pnp_locator import ControlPoint, PixelGeoLocator, target_errors

DEFAULT_REGIONS = ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bridge MOT pixel tracks to GPS coordinates.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build = subparsers.add_parser("build", help="Build pixel-to-GPS calibration from MOT tracks and target GPS.")
    build.add_argument("--targets", required=True, type=Path, help="Target GPS CSV.")
    build.add_argument("--tracks", required=True, type=Path, help="MOT tracks CSV.")
    build.add_argument("--out", required=True, type=Path, help="Output calibration JSON.")
    build.add_argument("--image-width", required=True, type=int, help="Image width in pixels.")
    build.add_argument("--image-height", required=True, type=int, help="Image height in pixels.")
    build.add_argument("--edge-margin-ratio", type=float, default=0.25, help="Outer region margin ratio.")
    build.add_argument("--min-samples", type=int, default=5, help="Minimum samples per track.")
    build.add_argument("--target-height", type=float, default=0.0, help="Default target height in meters.")

    query = subparsers.add_parser("query", help="Convert one pixel point to GPS.")
    query.add_argument("--calibration", required=True, type=Path, help="Calibration JSON from build.")
    query.add_argument("--x", required=True, type=float, help="Pixel x.")
    query.add_argument("--y", required=True, type=float, help="Pixel y.")
    query.add_argument("--height", type=float, help="Target height in meters.")

    annotate = subparsers.add_parser("annotate-tracks", help="Append GPS columns to a MOT tracks CSV.")
    annotate.add_argument("--calibration", required=True, type=Path, help="Calibration JSON from build.")
    annotate.add_argument("--tracks", required=True, type=Path, help="Input MOT tracks CSV.")
    annotate.add_argument("--out", required=True, type=Path, help="Output CSV with GPS columns.")
    annotate.add_argument("--height", type=float, help="Target height in meters.")

    return parser.parse_args()


def region_anchors(width: int, height: int) -> dict[str, tuple[float, float]]:
    return {
        "P1": (0.0, 0.0),
        "P2": (width / 2.0, 0.0),
        "P3": (float(width), 0.0),
        "P4": (float(width), height / 2.0),
        "P5": (float(width), float(height)),
        "P6": (width / 2.0, float(height)),
        "P7": (0.0, float(height)),
        "P8": (0.0, height / 2.0),
    }


def point_region(x: float, y: float, width: int, height: int, margin_ratio: float) -> str | None:
    mx = width * margin_ratio
    my = height * margin_ratio
    left = x <= mx
    right = x >= width - mx
    top = y <= my
    bottom = y >= height - my

    if top and left:
        return "P1"
    if top and right:
        return "P3"
    if bottom and right:
        return "P5"
    if bottom and left:
        return "P7"
    if top:
        return "P2"
    if right:
        return "P4"
    if bottom:
        return "P6"
    if left:
        return "P8"
    return None


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def normalize_target_row(row: dict[str, str], default_height_m: float) -> dict[str, object]:
    target_id = (row.get("target_id") or row.get("点位") or row.get("id") or "").strip()
    region = (row.get("region") or row.get("区域") or "").strip()
    lon_text = (row.get("lon") or row.get("经度") or "").strip()
    lat_text = (row.get("lat") or row.get("纬度") or "").strip()
    height_text = (row.get("height_m") or row.get("高度") or "").strip()

    if not target_id:
        raise ValueError(f"target row is missing target_id/点位: {row}")
    if not lon_text or not lat_text:
        raise ValueError(f"target {target_id} is missing lon/lat")

    if not region:
        if target_id in DEFAULT_REGIONS:
            region = target_id
        elif target_id.isdigit():
            idx = int(target_id)
            if 1 <= idx <= len(DEFAULT_REGIONS):
                region = DEFAULT_REGIONS[idx - 1]
    if region not in DEFAULT_REGIONS:
        raise ValueError(f"target {target_id} has invalid or missing region: {region!r}")

    return {
        "target_id": target_id,
        "region": region,
        "lon": float(lon_text),
        "lat": float(lat_text),
        "height_m": float(height_text) if height_text else default_height_m,
    }


def load_targets(path: Path, default_height_m: float) -> dict[str, dict[str, object]]:
    rows = [normalize_target_row(row, default_height_m) for row in read_csv(path)]
    targets: dict[str, dict[str, object]] = {}
    for row in rows:
        region = str(row["region"])
        if region in targets:
            raise ValueError(f"duplicate target region in {path}: {region}")
        targets[region] = row
    if len(targets) < 4:
        raise ValueError("at least four target GPS rows are required")
    return targets


def usable_track_row(row: dict[str, str]) -> bool:
    state = (row.get("state") or "").lower()
    if state and "predicted" in state:
        return False
    return bool(row.get("track_id") and row.get("x") and row.get("y"))


def aggregate_tracks(path: Path, min_samples: int) -> list[dict[str, object]]:
    grouped: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for row in read_csv(path):
        if not usable_track_row(row):
            continue
        grouped[row["track_id"].strip()].append((float(row["x"]), float(row["y"])))

    summaries = []
    for track_id, points in grouped.items():
        if len(points) < min_samples:
            continue
        arr = np.asarray(points, dtype=float)
        summaries.append(
            {
                "track_id": track_id,
                "x": float(np.median(arr[:, 0])),
                "y": float(np.median(arr[:, 1])),
                "samples": len(points),
            }
        )
    return summaries


def assign_tracks_to_regions(
    tracks: Iterable[dict[str, object]],
    width: int,
    height: int,
    margin_ratio: float,
) -> dict[str, dict[str, object]]:
    anchors = region_anchors(width, height)
    assignments: dict[str, dict[str, object]] = {}
    for track in tracks:
        x = float(track["x"])
        y = float(track["y"])
        region = point_region(x, y, width, height, margin_ratio)
        if region is None:
            continue
        distance = math.hypot(x - anchors[region][0], y - anchors[region][1])
        current = assignments.get(region)
        if current is None or distance < float(current["anchor_distance"]):
            assignments[region] = {**track, "region": region, "anchor_distance": distance}
    return assignments


def build_control_points(
    targets_by_region: dict[str, dict[str, object]],
    tracks_by_region: dict[str, dict[str, object]],
) -> list[ControlPoint]:
    missing = sorted(set(targets_by_region) - set(tracks_by_region))
    if missing:
        raise ValueError(f"MOT tracks did not produce required target regions: {', '.join(missing)}")

    controls = []
    for region in DEFAULT_REGIONS:
        if region not in targets_by_region:
            continue
        target = targets_by_region[region]
        track = tracks_by_region[region]
        controls.append(
            ControlPoint(
                target_id=str(target["target_id"]),
                region=region,
                pixel_x=float(track["x"]),
                pixel_y=float(track["y"]),
                lon=float(target["lon"]),
                lat=float(target["lat"]),
                height_m=float(target["height_m"]),
            )
        )
    return controls


def save_calibration(
    path: Path,
    locator: PixelGeoLocator,
    controls: list[ControlPoint],
    tracks_by_region: dict[str, dict[str, object]],
    image_width: int,
    image_height: int,
    target_csv: Path,
    tracks_csv: Path,
) -> None:
    errors = target_errors(locator, controls)
    payload = {
        "version": 1,
        "image_width": image_width,
        "image_height": image_height,
        "target_csv": str(target_csv),
        "tracks_csv": str(tracks_csv),
        "locator": locator.to_dict(),
        "control_points": [
            {
                "target_id": cp.target_id,
                "region": cp.region,
                "pixel_x": cp.pixel_x,
                "pixel_y": cp.pixel_y,
                "lon": cp.lon,
                "lat": cp.lat,
                "height_m": cp.height_m,
                "track_id": tracks_by_region[cp.region]["track_id"],
                "track_samples": tracks_by_region[cp.region]["samples"],
            }
            for cp in controls
        ],
        "target_errors": errors,
        "mean_plane_error_m": float(np.mean([row["plane_error_m"] for row in errors])),
        "max_plane_error_m": float(np.max([row["plane_error_m"] for row in errors])),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_locator(path: Path) -> PixelGeoLocator:
    data = json.loads(path.read_text(encoding="utf-8"))
    return PixelGeoLocator.from_dict(data["locator"])


def command_build(args: argparse.Namespace) -> None:
    targets = load_targets(args.targets, args.target_height)
    tracks = aggregate_tracks(args.tracks, args.min_samples)
    tracks_by_region = assign_tracks_to_regions(
        tracks,
        width=args.image_width,
        height=args.image_height,
        margin_ratio=args.edge_margin_ratio,
    )
    controls = build_control_points(targets, tracks_by_region)
    locator = PixelGeoLocator.from_targets(controls)
    save_calibration(args.out, locator, controls, tracks_by_region, args.image_width, args.image_height, args.targets, args.tracks)
    errors = target_errors(locator, controls)
    mean_error = float(np.mean([row["plane_error_m"] for row in errors]))
    max_error = float(np.max([row["plane_error_m"] for row in errors]))
    print(f"wrote calibration: {args.out}")
    print(f"control_points: {len(controls)}")
    print(f"mean_plane_error_m: {mean_error:.4f}")
    print(f"max_plane_error_m: {max_error:.4f}")


def command_query(args: argparse.Namespace) -> None:
    locator = load_locator(args.calibration)
    point = locator.locate_pixel(args.x, args.y, args.height)
    print(f"lat={point.lat:.10f}")
    print(f"lon={point.lon:.10f}")
    print(f"height_m={point.height_m:.3f}")


def command_annotate_tracks(args: argparse.Namespace) -> None:
    locator = load_locator(args.calibration)
    rows = read_csv(args.tracks)
    if not rows:
        raise ValueError(f"no rows in {args.tracks}")
    fieldnames = list(rows[0].keys())
    for field in ("lat", "lon", "height_m"):
        if field not in fieldnames:
            fieldnames.append(field)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            if row.get("x") and row.get("y"):
                point = locator.locate_pixel(float(row["x"]), float(row["y"]), args.height)
                row["lat"] = f"{point.lat:.10f}"
                row["lon"] = f"{point.lon:.10f}"
                row["height_m"] = f"{point.height_m:.3f}"
            writer.writerow(row)
    print(f"wrote annotated tracks: {args.out}")


def main() -> None:
    args = parse_args()
    if args.command == "build":
        command_build(args)
    elif args.command == "query":
        command_query(args)
    elif args.command == "annotate-tracks":
        command_annotate_tracks(args)
    else:
        raise ValueError(f"unknown command: {args.command}")


if __name__ == "__main__":
    main()
