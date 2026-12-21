#!/usr/bin/env bash
# Run on office: how much do focal length and surface height depend on how hard the RTK priors pull?
# Same start (stage1/staged_enu_pp), RTK sigma times 0.03 ... 10. About 1 minute.
cd ~/Projects/OrthoGen/work/colmap_60
one() {
  R="weight$1_pp"; mkdir -p "sparse/$R/0"
  scripts/py.sh prepare.py db base.db "db/$R.db" --frame enu --sigma-scale "$1"
  scripts/colmap.sh "$R" pose_prior_mapper --database_path "/w/db/$R.db" --image_path /data --Mapper.num_threads 5 \
    --Mapper.random_seed 1 --Mapper.extract_colors 0 --Mapper.ba_refine_principal_point 1 \
    --input_path /w/stage1/staged_enu_pp/0 --output_path "/w/sparse/$R/0"
}
export -f one; printf '%s\n' 0.03 0.1 0.3 3 10 | xargs -P 5 -I{} bash -c 'one {}'
