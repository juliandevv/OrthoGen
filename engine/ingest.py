"""Flight folder -> frames.json, COLMAP's image list and start camera.   ingest.py
Reads only the XMP of every file. Takes a flat folder, or RGB in jpg_files/ and MS in tif_files/ or beside it. A capture needs its RGB; it needs all
four bands to be mapped. Frames without a fixed RTK position stay in the solve without a position prior."""
import re
from concurrent.futures import ThreadPoolExecutor
from scipy.optimize import least_squares
from lib import *
OBLIQUE = -80            # gimbal pitch above this, in degrees, is an oblique frame

def xmp(p):
    b = open(p, "rb").read(300_000); i = b.find(b"<x:xmpmeta"); assert i >= 0, f"no XMP in {p.name}"
    return dict(re.findall(r'drone-dji:(\w+)="([^"]*)"', b[i:b.find(b"</x:xmpmeta>", i)].decode("utf8", "replace")))
def dewarp(x, w, h): v = [float(a) for a in x["DewarpData"].split(";")[1].split(",")]; return dict(fx=v[0], fy=v[1], cx=w/2+v[2], cy=h/2+v[3], d=v[4:9], w=w, h=h)

def one(p):
    s = p.name[:-6]; x = xmp(p); f = lambda k: float(x[k]); r = dict(rgb=str(p.relative_to(DATA)), lla=[f("GpsLatitude"), f("GpsLongitude"), f("AbsoluteAltitude")], height=f("RelativeAltitude"), pitch=f("GimbalPitchDegree"),
        fixed=x.get("RtkFlag") == "50", sigma=[float(x.get(k, "nan")) for k in ("RtkStdLon", "RtkStdLat", "RtkStdHgt")], vel=[f("FlightYSpeed"), f("FlightXSpeed")], ms={})      # vel: east, north
    r["oblique"] = r["pitch"] > OBLIQUE; r["fixed"] &= bool(np.isfinite(r["sigma"]).all() and min(r["sigma"]) > 0); cams = dict(RGB=dewarp(x, RW, RH))
    for b, e in SUF.items():
        q = next((q for q in (p.with_name(s+e), p.parent.parent/"tif_files"/(s+e), p.parent.parent/(s+e), DATA/(s+e)) if q.exists()), None)
        if q: y = xmp(q); r["ms"][b] = str(q.relative_to(DATA)); cams[b] = dewarp(y, MW, MH)
    r["mapped"] = not r["oblique"] and len(r["ms"]) == 4
    return s, r, cams

if __name__ == "__main__":
    J = sorted(DATA.rglob("*_D.JPG")); assert J, "no *_D.JPG in the flight folder"
    with ThreadPoolExecutor(16) as ex: R = list(ex.map(one, J))
    F = {s: r for s, r, _ in R}; assert len(F) == len(J), "two RGB files with the same name"
    L = np.array([r["lla"] for r in F.values()]); ref = np.median(L, 0).tolist(); epsg = (32600 if ref[0] > 0 else 32700) + int((ref[1]+180)//6) + 1
    h = float(np.median([r["height"] for r in F.values() if not r["oblique"]])); dji = next((c for _, _, c in R if len(c) == 5), None); assert dji, "no capture has all four MS bands next to its RGB"; C = dji["RGB"]
    # COLMAP's OPENCV model has no k3: refit k1 and k2 to DJI's lens
    g = np.stack(np.meshgrid(np.linspace(0, RW, 60), np.linspace(0, RH, 45)), -1).reshape(-1, 2); n = rays(g, C)
    k = least_squares(lambda p: (np.stack(lens(n[:, 0], n[:, 1], {**C, "d": [*p, *C["d"][2:4], 0]}))-g.T).ravel(), C["d"][:2], x_scale=.01).x
    ob = [s for s in F if F[s]["oblique"]]; calib = json.load(open("/engine/calib.json"))["opencv"]
    start = [C["fx"], C["fy"], C["cx"], C["cy"], *k, *C["d"][2:4]]
    dump(dict(ref=ref, epsg=epsg, height=h, gsd=np.floor(h/calib[0]*1000+.05)/1000, cams=dji, colmap_start=start, hold=calib, captures=F), "frames.json")
    (W/"images.txt").write_text("\n".join(r["rgb"] for r in F.values())+"\n"); (W/"start.txt").write_text(",".join(map(repr, map(float, start)))); (W/"oblique_count").write_text(str(len(ob)))
    v = np.array([np.hypot(*r["vel"]) for r in F.values()])
    print(f"{len(F)} captures, {len(ob)} oblique, {sum(not r['fixed'] for r in F.values())} without fixed RTK, {sum(not r['mapped'] and not r['oblique'] for r in F.values())} nadir with missing bands; height {h:.1f} m, speed median {np.median(v):.1f} m/s")
