#!/usr/bin/env bash
# Run on office: every comparison. Results go to results/*.json and *.png. About two minutes, after the solves and DSMs.
# Order of the whole study: 01_features, 02_solves, 02b_staged, 02c_weights, 02d_converge, 03_dense inc_enu_pp 1320,
# 04_after_dense (clean timings, nadir-only fusion, 2640 px), 05_fusion inc_enu_pp_1320, 06_compare.
cd ~/Projects/OrthoGen/work/colmap_60
scripts/dsm.sh control > logs/dsm_control.log 2>&1
(scripts/py.sh validate_conventions.py; scripts/py.sh scale_check.py; scripts/py.sh frames.py report; scripts/py.sh odx_scale.py) &
(scripts/py.sh compare_poses.py; scripts/py.sh sparse_surface.py) &
(scripts/py.sh independent_ba.py; scripts/py.sh swap_cameras.py) & wait
printf '%s\n' control_odx inc_enu_pp_1320_utm inc_enu_pp_1320nadir_utm inc_enu_pp_1320b_utm inc_enu_pp_2640_odx inc_enu_pp_2640_utm |
  xargs -P 3 -I{} scripts/py.sh compare_dsm.py {} /w/dsm/{}/dsm.tif
echo COMPARE_DONE
