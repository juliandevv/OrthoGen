#!/usr/bin/env bash
# Run on office from work/band_60: band_motion.py (or the script named) on the four flights matched by match_bands.py.
set -euo pipefail
f() { find /shared/storage -maxdepth 5 -type d -name "DJI_$1*" | head -1 | sed 's#^/shared/storage#/s#'; }
scripts/run_office.sh "${1:-band_motion.py}" corteva=/w/m_corteva.npz=/data "site2_50m=/w/m_site2_50m.npz=$(f 202609021031_006)" \
  "site3_150m=/w/m_site3_150m.npz=$(f 202609020956_002)" "site4_54m=/w/m_site4_54m.npz=$(f 202609231530_002)"
