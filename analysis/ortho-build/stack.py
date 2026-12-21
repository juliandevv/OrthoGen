"""Ours as one 8-band 1.3 cm file in the ODX harness's band order, for tools/measure_align.py.   stack.py <ours>"""
import sys, numpy as np, cv2, rasterio
from rasterio.windows import Window
d = f"/w/{sys.argv[1]}"; r, m = rasterio.open(d+"/rgb.tif"), rasterio.open(d+"/ms.tif"); T = 1024
p = dict(driver="GTiff", crs=r.crs, transform=r.transform, width=r.width, height=r.height, count=8, dtype="uint16", tiled=True, blockxsize=256, blockysize=256, compress="deflate", zlevel=1, num_threads=12, BIGTIFF="YES")
with rasterio.open(d+"/stack.tif", "w", **p) as o:
    for y in range(0, r.height, T):
        a = m.read([1, 2, 4, 3], window=Window(-4, y//2-4, r.width//2+8, T//2+8), boundless=True, fill_value=0); z = a == 0      # -> Red, Green, NIR, RedEdge
        for i in range(4):
            u = cv2.resize(a[i].astype(np.float32), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC); k = cv2.resize(np.uint8(z[i]), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST); u[k > 0] = 0
            o.write(np.uint16(np.clip(np.rint(u[8:-8, 8:-8]), 0, 65535)), i+1, window=Window(0, y, r.width, T))
        b = r.read(window=Window(0, y, r.width, T)).astype(np.uint16); o.write(b, [5, 6, 7, 8], window=Window(0, y, r.width, T))
