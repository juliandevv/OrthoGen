#!/usr/bin/env bash
# Run on office: point cloud -> DSM with ODX's own tools (raster.sh).
#   dsm.sh control          ODX's own cloud, to check that this chain reproduces ODX's dsm.tif
#   dsm.sh <run> <size>     dense/<run>_<size>/fused.ply, in ODX's frame ("odx") and in true UTM ("utm")
cd ~/Projects/OrthoGen/work/colmap_60; mkdir -p dsm
ox() { docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD":/w -v "$PWD/../combined_prewarp_60_full":/odx:ro -w /w --entrypoint bash webodm/nodeodx:gpu "$@"; }
if [ "$1" = control ]; then
  ox /w/scripts/raster.sh /odx/odm_georeferencing/odm_georeferenced_model.laz /w/dsm/control_odx; exit
fi
T="$1_$2"
one() {
  O="dsm/${T}_$1"; mkdir -p "$O"; M=$(scripts/py.sh frames.py matrix "$1") || exit 1
  ox -c "pdal translate -i /w/dense/$T/fused.ply -o /w/$O/cloud.laz -f transformation --filters.transformation.matrix='$M' --writers.las.scale_x=0.001 --writers.las.scale_y=0.001 --writers.las.scale_z=0.001 --writers.las.offset_x=auto --writers.las.offset_y=auto --writers.las.a_srs=EPSG:32617" &&
  ox /w/scripts/raster.sh "/w/$O/cloud.laz" "/w/$O"
}
one odx > "logs/dsm_${T}_odx.log" 2>&1 & one utm > "logs/dsm_${T}_utm.log" 2>&1 & wait
tail -n 4 logs/dsm_${T}_*.log
