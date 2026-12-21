"""Where is the MS camera at exposure, from its own RTK tag? Also saves small views of the frames with the largest leftover offsets.
   band_gap.py <name=matches.npz=images dir> ...   (prints distances only, never positions)"""
import sys, math
from pathlib import Path
import numpy as np, cv2
from band_rig import *
from match_bands import xmp, sec
for s in sys.argv[1:]:
    n, f, d = s.split("="); D = Path(d); Z = {p.name: p for p in D.rglob("*") if p.name.endswith(("_D.JPG", "_MS_G.TIF"))}; q = []
    for k in sorted(k for k in Z if k.endswith("_D.JPG"))[::max(1, len(Z)//160)]:
        g = k[:-6]+"_MS_G.TIF"
        if g not in Z: continue
        a, b = xmp(Z[k]), xmp(Z[g])
        try: la, lo, ma, mo = float(a["GpsLatitude"]), float(a["GpsLongitude"]), float(b["GpsLatitude"]), float(b["GpsLongitude"])
        except KeyError: continue
        v = np.array([float(a["FlightXSpeed"]), float(a["FlightYSpeed"])]); w = np.linalg.norm(v)
        e = np.array([(ma-la)*111132, (mo-lo)*111320*math.cos(math.radians(la))])
        if w > 2: q.append((e @ v/w/w*1e3, sec(b)-sec(a), (float(b["AbsoluteAltitude"])-float(a["AbsoluteAltitude"]))*100))
    q = np.array(q); print(f"{n}: n {len(q)}, MS position ahead of RGB / speed = {np.median(q[:,0]):.1f} ms (p10 {np.percentile(q[:,0],10):.1f}, p90 {np.percentile(q[:,0],90):.1f}); time tags {np.median(q[:,1])*1e3:.1f} ms; height {np.median(q[:,2]):.1f} cm")
    if n == "site2_50m":
        R = [r for r in load(f) if r["pitch"] < -80]; per_capture(R, "solved"); Q = []
        for r in R:
            m = r["m_R-RGB"]; e = und(m[:, 2:], RGB["solved"]) - pt(r["H"]["R"], und(m[:, :2], MS["R"])); Q.append((np.percentile(np.linalg.norm(e, axis=1), 90), r, m, e))
        Q.sort(key=lambda z: -z[0]); print("  p90 leftover per frame, RGB px:", [round(float(z[0]), 1) for z in Q])
        V = []
        for z in Q[:3]:
            im = cv2.resize(cv2.imread(str(Z[z[1]["stem"]+"_D.JPG"])), (660, 495))
            for (x, y), v in zip(z[2][:, 2:], np.linalg.norm(z[3], axis=1)): cv2.circle(im, (int(x/8), int(y/8)), 2, (0, 0, 255) if v > 4 else (0, 255, 255) if v > 2 else (0, 255, 0), -1)
            V.append(im)
        cv2.imwrite("/w/site2_worst.jpg", np.hstack(V))