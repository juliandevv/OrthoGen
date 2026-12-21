"""Speeds, gaps and headings of the four flights, and the RGB metadata of the three on the USB drive.   -> /w/meta.json"""
import numpy as np, glob, json
from pathlib import Path
from match_bands import xmp, sec
from multiprocessing import Pool
IDS = dict(site2="202609021031_006", site3="202609020956_002", site4="202609231530_002")
def g(p):
    x = xmp(p); return dict(p=str(p), v=[float(x["FlightXSpeed"]), float(x["FlightYSpeed"])], pitch=float(x["GimbalPitchDegree"]), yaw=float(x["GimbalYawDegree"]), fy=float(x["FlightYawDegree"]),
        t=sec(x), h=float(x["RelativeAltitude"]), lla=[float(x[k]) for k in ("GpsLatitude", "GpsLongitude", "AbsoluteAltitude")], sigma=[float(x[k]) for k in ("RtkStdLon", "RtkStdLat", "RtkStdHgt")])
if __name__ == "__main__":
    for f in sorted(glob.glob("/band/m_*.npz")):
        R = [r for r in np.load(f, allow_pickle=True)["R"] if "error" not in r]; n = [r for r in R if float(r["GimbalPitchDegree"]) < -80]
        v = np.array([np.hypot(float(r["FlightXSpeed"]), float(r["FlightYSpeed"])) for r in n])
        print(f, len(R), len(n), "speeds", np.sort(v).round(1).tolist(), "dt G", np.percentile([r["dt_G"]*1e3 for r in n], (0, 50, 100)).round(1), {b: round(float(np.median([r["dt_"+b] for r in n]))*1e3, 1) for b in ("G", "R", "RE", "NIR")})
    r = json.load(open("/ortho/rig.json"))
    for b, c in r["cams"].items(): print(b, c)
    M = {}
    with Pool(8) as P:
        for k, i in IDS.items():
            d = [Path(q) for q in glob.glob("/s/**/DJI_%s*" % i, recursive=True) if Path(q).is_dir()]
            J = sorted({p.name: p for q in d for p in q.rglob("*_D.JPG")}.values(), key=lambda p: p.name); M[k] = dict(zip([p.name[:-6] for p in J], P.map(g, J)))
            m = [a for a in M[k].values() if a["pitch"] < -80]; v = np.array([np.hypot(*a["v"]) for a in m])
            print(k, len(d), "folders", len(M[k]), "captures", len(m), "nadir; speeds", np.histogram(v, [0, .5, 1, 2, 3, 4, 5, 6, 8, 10, 12, 14])[0].tolist())
            d = [((np.degrees(np.arctan2(a["v"][1], a["v"][0]))-a["fy"]+180) % 360-180) for a in m if np.hypot(*a["v"]) > 1]; print("  travel minus flight yaw", np.percentile(d, (0, 5, 25, 50, 75, 95, 100)).round(0))
    json.dump(M, open("/w/meta.json", "w"))
