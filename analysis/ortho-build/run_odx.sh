#!/usr/bin/env bash
# Run on office: the reference recipe (combined-sfm --prewarp --full) on a newer ODX, by digest, as a new run.
# Expects this repo's orthogen/ and orthogen_cli.py in work/ortho_60/src. Refuses to overwrite a run.
#   run_odx.sh <run name> [extra combined-sfm options]
set -euo pipefail
B="$HOME/Projects/OrthoGen"; C="$B/work/ortho_60/src"; N="$1"; shift
IMG="${ODX_IMG:-webodm/nodeodx@sha256:29c26321ca4674c3ad81627bda94a4ce8c25ec16a1a02c7905dbe12efa558c6c}"   # ODX 3.8.8
test ! -e "$B/work/$N"
mkdir -p "$C/subset_test" "$C/work"
docker run --rm --cpus 20 --memory 22g --memory-swap 22g --gpus all --name "og-$N" --user "$(id -u):$(id -g)" -e HOME=/tmp -e CPL_TMPDIR=/tmp -e PYTHONPYCACHEPREFIX=/tmp/pycache \
  -v "$C":/project -v "$B/subset_test":/project/subset_test:ro -v "$B/work":/project/work -w /project \
  --entrypoint python3 "$IMG" /project/orthogen_cli.py combined-sfm --prewarp --full --max-concurrency 12 --name "$N" "$@"
