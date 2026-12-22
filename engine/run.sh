#!/usr/bin/env bash
# Run on office: one M3M flight folder -> co-registered RGB and 4-band MS orthophotos in work/<run name>/.
#   engine/run.sh <flight folder> <run name> [--from <stage>] [--hold] [--to <stage>]
# Stages: ingest features pairs match solve dense dsm bands rig ortho qa. A finished stage is skipped, so a stopped run is
# resumed with the same command. --from redoes a stage and all after it. --hold keeps the usual lens (calib.json) (done by itself
# when the flight has no oblique frames or the solved focal length isn't credible).
# Settings by environment: MEM (container limit, default 14g), DENSE_PX (stereo image width), ORTHO_ARGS.
# Every container takes work/.heavy.lock, so runs queue up behind each other: don't wrap this script in that lock.
set -euo pipefail
E=$(cd "$(dirname "$0")" && pwd); B="${ORTHOGEN_HOME:-$HOME/Projects/OrthoGen}"; SRC=$(realpath "$1"); RUN=$2; W="$B/work/$RUN"; shift 2; FROM=""; TO=""; HOLD=""
while [ $# -gt 0 ]; do case $1 in --from) FROM=$2; shift 2;; --to) TO=$2; shift 2;; --hold) HOLD=hold; shift;; *) echo "unknown option $1"; exit 2;; esac; done
COLMAP=colmap/colmap@sha256:4ffca49467bed9f1aef6944c5822d3da3b9257b3253fb4f0e22c012673185d98
TOOLS=webodm/nodeodx@sha256:fe0d62e7f80f946189b9c5de147ad3bef1d48451bece974ee6646c0a284736df        # Python, GDAL, OpenCV and OpenMVS; ODX itself is not used
STAGES=(ingest features pairs match solve dense dsm bands rig ortho qa); MEM=${MEM:-14g}; DENSE_PX=${DENSE_PX:-2640}
[ -e "$W" ] && [ ! -e "$W/.engine" ] && { echo "$W exists and isn't an engine run"; exit 2; }
[ -d "$SRC" ] || { echo "no flight folder $SRC"; exit 2; }          # or Docker would make an empty one
if [ -s "$W/.engine" ] && [ "$(cat "$W/.engine")" != "$SRC" ]; then echo "$W was made from another flight folder: use a new run name"; exit 2; fi
mkdir -p "$W/logs"; echo "$SRC" > "$W/.engine"
if [ -n "$FROM" ]; then hit=0; for s in "${STAGES[@]}"; do [ "$s" = "$FROM" ] && hit=1; [ $hit = 1 ] && rm -f "$W/logs/$s.done"; done; [ $hit = 1 ] || { echo "no stage $FROM"; exit 2; }; fi
box() { # box <image> <step name> <command...>
  local img=$1 n=$2; shift 2
  flock "$B/work/.heavy.lock" docker run --rm --name "og-$RUN-$n" --gpus all --cpus 20 --memory "$MEM" --memory-swap "$MEM" --user "$(id -u):$(id -g)" -e HOME=/tmp -e CPL_TMPDIR=/tmp -e PYTHONDONTWRITEBYTECODE=1 -e OPENBLAS_NUM_THREADS=1 -e GDAL_CACHEMAX=512 \
    -v "$SRC":/data:ro -v "$E":/engine:ro -v "$W":/w -w /w --entrypoint bash "$img" /engine/step.sh "$n" "$@"; }
py() { local n=$1; shift; box "$TOOLS" "$n" python3 "/engine/$@"; }
co() { local n=$1; shift; box "$COLMAP" "$n" colmap "$@"; }

s_ingest() { py ingest ingest.py; }
s_features() { rm -f "$W/db.db"; co features feature_extractor --database_path db.db --image_path /data --image_list_path images.txt --ImageReader.single_camera 1 --ImageReader.camera_model OPENCV --ImageReader.camera_params "$(cat "$W/start.txt")" \
  --FeatureExtraction.max_image_size 5280 --SiftExtraction.max_num_features 8192; }
s_pairs() { [ "$(cat "$W/oblique_count")" -gt 0 ] || HOLD=hold; py pairs priors.py $HOLD; }
s_match() { co match matches_importer --database_path db.db --match_list_path pairs.txt --match_type pairs; }
s_solve() {
  [ "$(cat "$W/oblique_count")" -gt 0 ] || HOLD=hold
  local C="--database_path db.db --image_path /data --Mapper.num_threads 16 --Mapper.random_seed 1 --Mapper.extract_colors 0" FIX="--Mapper.ba_refine_focal_length 0 --Mapper.ba_refine_extra_params 0 --Mapper.ba_refine_principal_point 0"
  rm -rf "$W/sparse" "$W/stage1"; mkdir -p "$W/sparse/0" "$W/stage1"; [ -z "$HOLD" ] || py pairs_hold priors.py hold
  co solve_1 pose_prior_mapper $C $FIX --output_path stage1          # lens fixed first: refining it while few frames are in can go astray
  local BIG; BIG=$(ls -S "$W"/stage1/*/images.bin | head -1); BIG=$(basename "$(dirname "$BIG")")
  if [ -n "$HOLD" ]; then cp "$W/stage1/$BIG"/*.bin "$W/sparse/0/"; else co solve_2 pose_prior_mapper $C --Mapper.ba_refine_principal_point 1 --input_path "stage1/$BIG" --output_path sparse/0; fi
  local r=0; py solved solved.py $HOLD || r=$?
  if [ $r = 3 ] && [ -z "$HOLD" ]; then echo "focal length not credible: solving again with the usual lens"; HOLD=hold; s_solve; else return $r; fi; }
s_dense() { rm -rf "$W/dense"; co undistort image_undistorter --image_path /data --input_path sparse/0 --output_path dense --max_image_size "$DENSE_PX"
  py export dense.py export; mkdir -p "$W/dense/maps"; printf 'Optimize = 7\nMin Views Filter = 1\n' > "$W/dense/Densify.ini"
  box "$TOOLS" stereo /code/SuperBuild/install/bin/OpenMVS/DensifyPointCloud -i /w/dense/scene.mvs -o /w/dense/cloud.mvs -w /w/dense/maps --dense-config-file /w/dense/Densify.ini --resolution-level 0 --max-resolution "$DENSE_PX" --min-resolution 640 --sub-resolution-levels 2 \
    --fusion-mode 1 --postprocess-dmaps 1 --estimate-roi 0 --crop-to-roi 0 --tower-mode 0 --estimate-colors 0 --estimate-normals 0 --max-threads 20 --cuda-device -1 --archive-type 3 -v 1; [ "$(ls "$W/dense/maps" | grep -c '[0-9].dmap')" -gt 0 ]; }
s_dsm() { py dsm dense.py dsm; [ -n "${KEEP:-}" ] || rm -rf "$W/dense/maps" "$W/dense/images"; }     # KEEP=1 keeps the depth maps (0.12 GB a frame)
s_bands() { py bands bands.py 10; }
s_rig() { py rig rig.py ${RIG_ARGS:-}; }
s_ortho() { py ortho ortho.py ${ORTHO_ARGS:-}; }
s_qa() { py qa qa.py; }

for s in "${STAGES[@]}"; do
  if [ ! -e "$W/logs/$s.done" ]; then echo "$(date +%T) $s"; set +e; ( set -e; "s_$s" ); r=$?; set -e; [ $r = 0 ] || { echo "FAILED in $s, see $W/logs/"; f=$(ls -t "$W/logs/"*.log | head -1); tail -c 2000 "$f" | tr '\r' '\n' | tail -n 20; exit 1; }; touch "$W/logs/$s.done"; fi
  [ "$s" = "$TO" ] && exit 0
done
echo "$(date +%T) done: $W"; BAD=$(grep -o '"[a-z0-9_]*": false' "$W/qa.json" | tr -d '":' | awk '{print $1}') || true; [ -z "$BAD" ] || { echo "WARNING: failed checks, look at $W/qa.json before using the map:"; echo "$BAD"; }
