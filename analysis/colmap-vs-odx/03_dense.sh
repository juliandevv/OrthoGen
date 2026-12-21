#!/usr/bin/env bash
# Run on office, detached: dense stereo and fusion for one solve, then a DSM with ODX's own rasteriser and settings.
#   03_dense.sh <run> <image size, e.g. 1320 (what ODX used) or 2640> [source images per view, default 20]
cd ~/Projects/OrthoGen/work/colmap_60
RUN=$1; SIZE=$2; NSRC=${3:-20}; D="dense/${RUN}_$SIZE"; T="${RUN}_$SIZE"
mkdir -p dense dsm
scripts/colmap.sh "undistort_$T" image_undistorter --image_path /data --input_path "/w/sparse/$RUN/0" --output_path "/w/$D" --max_image_size "$SIZE" --num_patch_match_src_images "$NSRC" || exit 1
scripts/colmap.sh "stereo_$T" patch_match_stereo --workspace_path "/w/$D" --PatchMatchStereo.max_image_size "$SIZE" --PatchMatchStereo.cache_size 12 || exit 1
scripts/colmap.sh "fuse_$T" stereo_fusion --workspace_path "/w/$D" --output_path "/w/$D/fused.ply" --StereoFusion.cache_size 12 || exit 1
scripts/dsm.sh "$RUN" "$SIZE"
echo "DENSE_DONE $T"
