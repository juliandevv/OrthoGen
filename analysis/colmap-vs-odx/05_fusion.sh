#!/usr/bin/env bash
# Run on office: fuse one set of depth maps with looser settings, then DSM and comparison for each.
#   05_fusion.sh <run>_<size>      defaults are 5 pixels, 10 deg normals, 1 % depth
cd ~/Projects/OrthoGen/work/colmap_60
S=$1
one() {  # tag, min pixels, max normal error, max depth error
  T="${S}$1"; mkdir -p "dense/$T"
  scripts/colmap.sh "fuse_$T" stereo_fusion --workspace_path "/w/dense/$S" --output_path "/w/dense/$T/fused.ply" --StereoFusion.cache_size 12 \
    --StereoFusion.num_threads 8 --StereoFusion.min_num_pixels "$2" --StereoFusion.max_normal_error "$3" --StereoFusion.max_depth_error "$4"
  head -c 400 "dense/$T/fused.ply" | grep -a "element vertex"
  scripts/dsm.sh "${T%_*}" "${T##*_}" > /dev/null
  scripts/py.sh compare_dsm.py "$T" "/w/dsm/${T}_odx/dsm.tif" 2>&1 | grep -v Warn
}
one a 3 10 0.01 > logs/fus_a.out & one b 2 10 0.01 > logs/fus_b.out & one c 2 30 0.02 > logs/fus_c.out & wait
cat logs/fus_[abc].out
