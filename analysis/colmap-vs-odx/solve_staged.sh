#!/usr/bin/env bash
# Run on office: like solve.sh, but map with DJI's intrinsics held fixed, then refine them in a second pass that
# starts from that model. Stops the early focal drift that single-stage solves of a flat block can fall into.
#   solve_staged.sh <run> <enu|utm> <all|nadir> <refine: none|f|fpp> <threads> [prepare.py db options...]
# none: intrinsics stay fixed; f: focal + distortion; fpp: also the principal point
cd ~/Projects/OrthoGen/work/colmap_60
RUN=$1; FRAME=$2; LIST=$3; REF=$4; TH=$5; shift 5
mkdir -p db "stage1/$RUN" "sparse/$RUN" results
scripts/py.sh prepare.py db base.db "db/$RUN.db" --frame "$FRAME" "$@" || exit 1
C=(--database_path "/w/db/$RUN.db" --image_path /data --Mapper.image_list_path "/w/lists/$LIST.txt"
   --Mapper.num_threads "$TH" --Mapper.random_seed 1 --Mapper.extract_colors 0)
FIX=(--Mapper.ba_refine_focal_length 0 --Mapper.ba_refine_extra_params 0 --Mapper.ba_refine_principal_point 0)
if [ "$REF" = none ]; then
  scripts/colmap.sh "$RUN" pose_prior_mapper "${C[@]}" "${FIX[@]}" --output_path "/w/sparse/$RUN"; exit
fi
scripts/colmap.sh "${RUN}_s1" pose_prior_mapper "${C[@]}" "${FIX[@]}" --output_path "/w/stage1/$RUN"
PP=0; [ "$REF" = fpp ] && PP=1
mkdir -p "sparse/$RUN/0"
scripts/colmap.sh "$RUN" pose_prior_mapper "${C[@]}" --Mapper.ba_refine_principal_point $PP \
  --input_path "/w/stage1/$RUN/0" --output_path "/w/sparse/$RUN/0"
ls stage1/$RUN sparse/$RUN sparse/$RUN/0
