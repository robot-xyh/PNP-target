# Field Setup Documentation

现场详细操作请查看：[现场布置与测试手册.md](现场布置与测试手册.md)。

Placement diagram: [target_layout.svg](target_layout.svg).

## Quick Commands

Build calibration from filled target GPS CSV and MOT tracks:

```bash
python3 mot_geo_bridge.py build \
  --targets templates/calibration_targets.csv \
  --tracks MOT/outputs/auto_init_tracks.csv \
  --out calibration.json \
  --image-width 640 \
  --image-height 512
```

Query GPS for one pixel:

```bash
python3 mot_geo_bridge.py query --calibration calibration.json --x 293 --y 250
```

Append GPS columns to a MOT track CSV:

```bash
python3 mot_geo_bridge.py annotate-tracks \
  --calibration calibration.json \
  --tracks MOT/outputs/tracks.csv \
  --out MOT/outputs/tracks_geo.csv
```
