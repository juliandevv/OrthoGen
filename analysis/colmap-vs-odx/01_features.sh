#!/usr/bin/env bash
# Run on office: starting intrinsics, SIFT features and exhaustive matching -> base.db
cd ~/Projects/OrthoGen/work/colmap_60
scripts/py.sh prepare.py init
P=$(python3 -c "import json;print(','.join(repr(x) for x in json.load(open('start.json'))['opencv']))")
rm -f base.db
scripts/colmap.sh extract feature_extractor --database_path /w/base.db --image_path /data --image_list_path /w/lists/all.txt \
  --ImageReader.single_camera 1 --ImageReader.camera_model OPENCV --ImageReader.camera_params "$P" \
  --FeatureExtraction.max_image_size 5280 --SiftExtraction.max_num_features 8192
scripts/colmap.sh match exhaustive_matcher --database_path /w/base.db
