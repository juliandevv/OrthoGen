#!/usr/bin/env bash
# Run on office, detached: the two-stage solves. Five at a time, 5 threads each.
cd ~/Projects/OrthoGen/work/colmap_60
w() { python3 scripts/withhold.py "$@"; }
J=(); add() { J+=("$*"); }
add staged_enu_pp         enu all   fpp  5
add staged_nadir_pp       enu nadir fpp  5
add staged_nadir_f        enu nadir f    5
add staged_nadir_fixed    enu nadir none 5
add staged_f              enu all   f    5
add staged_fixed          enu all   none 5
# staged_full_pp (--model FULL_OPENCV) is left out: its second stage was stopped after 5 minutes
add staged_keep5_pp       enu all   fpp  5 --withhold "$(w keep5)"
add staged_keep5_nadir_pp enu nadir fpp  5 --withhold "$(w keep5)"
for k in 0 1 2 3 4; do add "staged_fold${k}_nadir_pp" enu nadir fpp 5 --withhold "$(w fold $k)"; done
printf '%s\n' "${J[@]}" | xargs -P 5 -L 1 scripts/solve_staged.sh
echo STAGED_DONE
