#!/usr/bin/env bash
# Run on office: does COLMAP's refinement stop early? Repeat the second stage with a much larger iteration budget.
cd ~/Projects/OrthoGen/work/colmap_60
one() {
  L=all; [[ $1 == *nadir* ]] && L=nadir
  mkdir -p "sparse/${1}_long/0"; cp "db/$1.db" "db/${1}_long.db"
  scripts/colmap.sh "${1}_long" pose_prior_mapper --database_path "/w/db/$1.db" --image_path /data --Mapper.image_list_path /w/lists/$L.txt \
    --Mapper.num_threads 8 --Mapper.random_seed 1 --Mapper.extract_colors 0 --Mapper.ba_refine_principal_point 1 \
    --Mapper.ba_global_max_num_iterations 500 --Mapper.ba_global_max_refinements 30 --Mapper.ba_global_max_refinement_change 0.00001 \
    --input_path "/w/sparse/$1/0" --output_path "/w/sparse/${1}_long/0"
}
one staged_enu_pp & one staged_nadir_pp & wait
