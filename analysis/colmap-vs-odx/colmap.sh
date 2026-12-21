#!/usr/bin/env bash
# Run on office: one COLMAP command in the pinned image, timed by step.sh.
#   colmap.sh <step-name> <colmap args...>
# Inside the container: /data = subset_test (read only), /w = work/colmap_60.
set -euo pipefail
W="${COLMAP60:-$HOME/Projects/OrthoGen/work/colmap_60}"
IMG=colmap/colmap@sha256:4ffca49467bed9f1aef6944c5822d3da3b9257b3253fb4f0e22c012673185d98
NAME="$1"; shift
exec docker run --rm --name "og60-$NAME" --gpus all --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$HOME/Projects/OrthoGen/subset_test":/data:ro -v "$W":/w -w /w \
  --entrypoint bash "$IMG" /w/scripts/step.sh "$NAME" colmap "$@"
