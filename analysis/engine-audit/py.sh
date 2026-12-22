#!/usr/bin/env bash
# Run on office: an audit script on the ODX Python, queued behind the heavy lock.   py.sh <engine run> <flight folder> <script.py> [args]
# /w = the engine run, /runs = work, /data = flight, /engine = engine code: all read only. Results go to /a = work/audit_eng.
set -euo pipefail
B="$HOME/Projects/OrthoGen"; R=$1; D=$2; S=$3; shift 3
exec flock "$B/work/.heavy.lock" docker run --rm --name "og-audit-$(basename "${S%.py}")" --cpus 12 --memory 12g --memory-swap 12g --user "$(id -u):$(id -g)" -e RUN="$R" -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/engine -e OPENBLAS_NUM_THREADS=1 -e GDAL_CACHEMAX=512 \
  -v "$B/work/$R":/w:ro -v "$B/work":/runs:ro -v "$D":/data:ro -v "$B/work/engine_src":/engine:ro -v "$B/work/audit_eng":/a -w /a --entrypoint python3 webodm/nodeodx@sha256:fe0d62e7f80f946189b9c5de147ad3bef1d48451bece974ee6646c0a284736df "/a/$S" "$@"