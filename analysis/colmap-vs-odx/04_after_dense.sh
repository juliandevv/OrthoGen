#!/usr/bin/env bash
# Run on office, detached, after 03_dense.sh inc_enu_pp 1320: clean timings (nothing else running), a fusion that
# uses only the nadir depth maps, then dense stereo again at twice the image size.
cd ~/Projects/OrthoGen/work/colmap_60
until grep -q DENSE_DONE logs/03_1320.out; do sleep 3; done
DB="--database_path /w/db/inc_enu_pp.db --image_path /data"
mkdir -p timing/{global,global_prior/0,s1,staged/0}
scripts/colmap.sh time_global global_mapper $DB --output_path /w/timing/global --GlobalMapper.ba_refine_principal_point 1 --GlobalMapper.random_seed 1
scripts/colmap.sh time_global_prior pose_prior_mapper $DB --input_path /w/timing/global/0 --output_path /w/timing/global_prior/0 --Mapper.ba_refine_principal_point 1 --Mapper.random_seed 1 --Mapper.extract_colors 0
scripts/colmap.sh time_staged_s1 pose_prior_mapper $DB --output_path /w/timing/s1 --Mapper.random_seed 1 --Mapper.extract_colors 0 --Mapper.ba_refine_focal_length 0 --Mapper.ba_refine_extra_params 0
scripts/colmap.sh time_staged_s2 pose_prior_mapper $DB --input_path /w/timing/s1/0 --output_path /w/timing/staged/0 --Mapper.ba_refine_principal_point 1 --Mapper.random_seed 1 --Mapper.extract_colors 0
# nadir-only fusion on the same depth maps: hard-linked workspace with a shorter fusion list
A=dense/inc_enu_pp_1320; B=dense/inc_enu_pp_1320nadir
rm -rf "$B"; cp -al "$A" "$B"; rm -f "$B/fused.ply" "$B/fused.ply.vis" "$B/stereo/fusion.cfg"
grep -vE '_03(8[5-9]|9[01])_D' "$A/stereo/fusion.cfg" > "$B/stereo/fusion.cfg"; wc -l "$A/stereo/fusion.cfg" "$B/stereo/fusion.cfg"
scripts/colmap.sh fuse_inc_enu_pp_1320nadir stereo_fusion --workspace_path "/w/$B" --output_path "/w/$B/fused.ply" --StereoFusion.cache_size 12
scripts/dsm.sh inc_enu_pp 1320nadir
echo AFTER1_DONE
scripts/03_dense.sh inc_enu_pp 2640 10
echo AFTER_DONE
