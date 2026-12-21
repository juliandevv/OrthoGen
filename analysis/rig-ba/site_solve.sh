#!/usr/bin/env bash
# Run on office: two-stage COLMAP solve of a flight's RGB (as solve_staged.sh, principal point freed in stage 2).   site_solve.sh <site>  -> work/rigba_60/<site>/sparse/0
set -uo pipefail
B=$HOME/Projects/OrthoGen/work; W=$B/rigba_60; S=$1; cd "$W"
IMG=colmap/colmap@sha256:4ffca49467bed9f1aef6944c5822d3da3b9257b3253fb4f0e22c012673185d98
bash scripts/py.sh site_prep.py "$S" init; D="/shared/storage$(cat "$S/dir.txt")"; mkdir -p "$S/s1" "$S/sparse/0" "$S/logs"
co() { local n=$1 t=$SECONDS; shift; flock "$B/.heavy.lock" docker run --rm --name "og-ba-$S-$n" --gpus all --cpus 12 --memory 12g --memory-swap 12g --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$D":/img:ro -v "$W/$S":/w -w /w \
  --entrypoint colmap "$IMG" "$@" > "$S/logs/$n.log" 2>&1; echo "$S $n exit $? $((SECONDS-t)) s"; }
if [ ! -f "$S/base.db" ]; then
  co ex feature_extractor --database_path /w/base.db --image_path /img --image_list_path /w/rgb.txt --ImageReader.single_camera 1 --ImageReader.camera_model OPENCV --ImageReader.camera_params "$(cat "$S/cam.txt")" \
    --FeatureExtraction.max_image_size 3200 --FeatureExtraction.num_threads 6 --SiftExtraction.max_num_features 4096
  co match spatial_matcher --database_path /w/base.db --SpatialMatching.max_num_neighbors 40 --SpatialMatching.max_distance 200
fi
bash scripts/py.sh site_prep.py "$S" db
C=(--database_path /w/run.db --image_path /img --Mapper.num_threads 12 --Mapper.random_seed 1 --Mapper.extract_colors 0)
co s1 pose_prior_mapper "${C[@]}" --Mapper.ba_refine_focal_length 0 --Mapper.ba_refine_extra_params 0 --Mapper.ba_refine_principal_point 0 --output_path /w/s1
co s2 pose_prior_mapper "${C[@]}" --Mapper.ba_refine_principal_point 1 --input_path /w/s1/0 --output_path /w/sparse/0
ls "$S/s1" "$S/sparse/0"; tail -3 "$S/logs/s2.log"
