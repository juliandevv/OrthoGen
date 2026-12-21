#!/usr/bin/env bash
# Run on office from work/band_60: COLMAP on the second flight, RGB and Green as two free cameras. Output: site2/sparse/<run>/0
#  rig: RGB + Green, all frames   rgb: RGB, all frames   nadir_block / nadir_dji: RGB nadir, intrinsics held at the test block's / DJI's
set -uo pipefail
P=$HOME/Projects/OrthoGen; D=$(find /shared/storage -maxdepth 5 -type d -name "DJI_202609021031_006*" | head -1)
IMG=colmap/colmap@sha256:4ffca49467bed9f1aef6944c5822d3da3b9257b3253fb4f0e22c012673185d98
py() { docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONPYCACHEPREFIX=/tmp/pyc -v "$D":/data:ro -v "$P/work/colmap_60":/colmap:ro \
  -v "$P/work/band_60":/w -w /w --entrypoint python3 webodm/nodeodx:gpu "/w/scripts/$@"; }
co() { local n=$1 t=$SECONDS; shift; docker run --rm --name "og-site2-$n" --gpus all --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$D":/data:ro -v "$P/work/band_60/site2":/w -w /w \
  --entrypoint colmap "$IMG" "$@" > "site2/logs/$n.log" 2>&1; echo "$n exit $? $((SECONDS-t)) s"; }
if [ "${1:-all}" != map ]; then
  py site2_prep.py init; rm -f site2/base.db
  for c in rgb g; do co "ex_$c" feature_extractor --database_path /w/base.db --image_path /w/img --image_list_path /w/lists/$c.txt --ImageReader.single_camera 1 \
    --ImageReader.camera_model OPENCV --ImageReader.camera_params "$(cat site2/cam_$c.txt)" --FeatureExtraction.max_image_size 5280 --SiftExtraction.max_num_features 8192; done
  co match exhaustive_matcher --database_path /w/base.db
fi
FIX="--Mapper.ba_refine_focal_length 0 --Mapper.ba_refine_extra_params 0 --Mapper.ba_refine_principal_point 0"
run() { local n=$1 l=$2 cam=$3 two=$4 th=$5; mkdir -p "site2/s1/$n" "site2/sparse/$n/0"; py site2_prep.py db "$n.db" "$cam"
  local C="--database_path /w/db/$n.db --image_path /w/img --Mapper.image_list_path /w/lists/$l.txt --Mapper.num_threads $th --Mapper.random_seed 1 --Mapper.extract_colors 0"
  if [ "$two" = 1 ]; then co "${n}_s1" pose_prior_mapper $C $FIX --output_path "/w/s1/$n"
    co "$n" pose_prior_mapper $C --Mapper.ba_refine_principal_point 1 --input_path "/w/s1/$n/0" --output_path "/w/sparse/$n/0"
  else co "$n" pose_prior_mapper $C $FIX --output_path "/w/sparse/$n"; fi; }
run rig all dji 1 8 & run rgb rgb dji 1 4 & run nadir_block nadir block 0 4 & run nadir_dji nadir dji 0 4 & wait
ls site2/s1/* site2/sparse/*
