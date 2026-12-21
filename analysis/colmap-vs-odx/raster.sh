#!/usr/bin/env bash
# Runs inside the ODX image: point cloud (.laz, UTM) -> <outdir>/dsm.tif the way ODX does it: renderdem with the
# reference run's arguments, layers stacked smallest radius on top, gaps filled, fastrasterfilter smoothing.
set -euo pipefail
B=/code/SuperBuild/install/bin; IN=$1; O=$2; mkdir -p "$O/tiles"
$B/renderdem "$IN" --outdir "$O/tiles" --output-type max --radiuses 0.02,0.028284271247461905,0.04000000000000001 \
  --resolution 0.013000000000000001 --max-tiles 150 --decimation 1 --classification -1 --tile-size 4096 --force
cd "$O"; ls tiles | head -3
V=()
for r in $(ls tiles | sed -E 's/^r([0-9.]+)_.*/\1/' | sort -rg | uniq); do   # largest radius first, so smallest ends on top
  gdalbuildvrt -q "r$r.vrt" tiles/r${r}_*.tif; V+=("r$r.vrt")
done
gdalbuildvrt -q merged.vrt "${V[@]}"
gdal_translate -q -co TILED=YES -co BIGTIFF=IF_SAFER -co COMPRESS=DEFLATE -co PREDICTOR=3 -co NUM_THREADS=8 merged.vrt tiles.tif
$B/fastrasterfilter tiles.tif --output dsm.tif --window-size 512 --radius 4 --co TILED=YES --co PREDICTOR=3 --co BIGTIFF=IF_SAFER --co COMPRESS=DEFLATE
rm -rf tiles tiles.tif *.vrt; ls -la
