#!/usr/bin/env bash
# Run on office, detached: the main solve (inc_enu_pp) alone, so its time is clean, then every one-stage variant,
# six at a time with 5 threads each; about 3 minutes.
cd ~/Projects/OrthoGen/work/colmap_60
folds() { python3 scripts/withhold.py "$@"; }
scripts/solve.sh inc_enu_pp enu all 1 -1
J=()
add() { J+=("$*"); }
add inc_enu            enu all   0 5
add inc_utm_pp         utm all   1 5
# inc_enu_full_pp (--model FULL_OPENCV) is left out: it wandered for 8 minutes and was stopped
add nadir_enu_pp       enu nadir 1 5
add nadir_enu          enu nadir 0 5
for k in 0 1 2 3 4; do add "fold${k}_enu_pp" enu all 1 5 --withhold "$(folds fold $k)"; done
for k in 0 1 2 3 4; do add "fold${k}_nadir_enu_pp" enu nadir 1 5 --withhold "$(folds fold $k)"; done
add keep5_enu_pp       enu all   1 5 --withhold "$(folds keep5)"
add keep5_enu          enu all   0 5 --withhold "$(folds keep5)"
add keep5_nadir_enu_pp enu nadir 1 5 --withhold "$(folds keep5)"
add keep5_nadir_enu    enu nadir 0 5 --withhold "$(folds keep5)"
printf '%s\n' "${J[@]}" | xargs -P 6 -L 1 scripts/solve.sh
# Global mapper: takes no position priors, so align it by running the prior bundle adjustment on its result.
mkdir -p sparse/global_pp sparse/global_prior_pp/0
scripts/colmap.sh global_pp global_mapper --database_path /w/db/inc_enu_pp.db --image_path /data --output_path /w/sparse/global_pp \
  --GlobalMapper.ba_refine_principal_point 1 --GlobalMapper.random_seed 1
scripts/colmap.sh global_prior_pp pose_prior_mapper --database_path /w/db/inc_enu_pp.db --image_path /data \
  --input_path /w/sparse/global_pp/0 --output_path /w/sparse/global_prior_pp/0 --Mapper.ba_refine_principal_point 1 \
  --Mapper.random_seed 1 --Mapper.extract_colors 0
echo ALLDONE
