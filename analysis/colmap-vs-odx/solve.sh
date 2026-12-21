#!/usr/bin/env bash
# Run on office: one incremental solve with RTK position priors.
#   solve.sh <run> <frame enu|utm> <list all|nadir> <refine principal point 0|1> [threads] [prepare.py db options...]
# Output: sparse/<run>/0. Priors keep their per-image sigma from the database.
cd ~/Projects/OrthoGen/work/colmap_60
RUN=$1; FRAME=$2; LIST=$3; PP=$4; TH=${5:--1}; shift 5
mkdir -p db "sparse/$RUN" results
scripts/py.sh prepare.py db base.db "db/$RUN.db" --frame "$FRAME" "$@" || exit 1
scripts/colmap.sh "$RUN" pose_prior_mapper --database_path "/w/db/$RUN.db" --image_path /data --output_path "/w/sparse/$RUN" \
  --Mapper.image_list_path "/w/lists/$LIST.txt" --Mapper.ba_refine_principal_point "$PP" --Mapper.num_threads "$TH" \
  --Mapper.random_seed 1 --Mapper.extract_colors 0
ls "sparse/$RUN"
