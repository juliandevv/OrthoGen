"""Second flight for COLMAP: image folder (RGB links + 8-bit Green), lists, starting cameras, and RTK priors per run.
   site2_prep.py init                       site2_prep.py db <out.db> <dji|block>     (RGB camera start: DJI's or the test block's)"""
import sys, os, json, math, shutil, sqlite3
from pathlib import Path
from multiprocessing import Pool
import numpy as np, cv2
from match_bands import xmp, n8
W = Path("/w/site2"); DJI_RGB = json.load(open("/colmap/start.json"))["opencv"]
G = [2179.5, 2184.159912109375, 1296+5.599975585938, 972-39.609985351562, .002927460009, -.042453899980, -.002335469937, .000732947025]
c = json.load(open("/colmap/results/poses.json"))["inc_enu_pp"]["cam"]; BLOCK = [c[k] for k in ("f", "fy", "cx", "cy", "k1", "k2", "p1", "p2")]
def conv(p): cv2.setNumThreads(1); cv2.imwrite(str(W/"img/g"/(p.name[:-9]+".png")), n8(cv2.imread(str(p), -1)))
def enu(lat, lon, h, r):
    a, e2 = 6378137.0, 0.0066943799901413; ec = lambda la, lo, z: np.array([(a/math.sqrt(1-e2*math.sin(la)**2)+z)*math.cos(la)*math.cos(lo), (a/math.sqrt(1-e2*math.sin(la)**2)+z)*math.cos(la)*math.sin(lo), (a/math.sqrt(1-e2*math.sin(la)**2)*(1-e2)+z)*math.sin(la)])
    la, lo = math.radians(r[0]), math.radians(r[1]); M = np.array([[-math.sin(lo), math.cos(lo), 0], [-math.sin(la)*math.cos(lo), -math.sin(la)*math.sin(lo), math.cos(la)], [math.cos(la)*math.cos(lo), math.cos(la)*math.sin(lo), math.sin(la)]])
    return M @ (ec(math.radians(lat), math.radians(lon), h) - ec(la, lo, r[2]))
if sys.argv[1] == "init":
    for d in ("img/rgb", "img/g", "lists", "db", "logs"): (W/d).mkdir(parents=True, exist_ok=True)
    J = sorted(Path("/data").glob("*_D.JPG")); M = {}
    for p in J:
        x = xmp(p); l = W/"img/rgb"/p.name
        if not l.is_symlink(): os.symlink(p, l)
        M[f"rgb/{p.name}"] = dict(lla=[float(x[k]) for k in ("GpsLatitude", "GpsLongitude", "AbsoluteAltitude")], sigma=[float(x[k]) for k in ("RtkStdLon", "RtkStdLat", "RtkStdHgt")],
                                  pitch=float(x["GimbalPitchDegree"]), v=[float(x["FlightXSpeed"]), float(x["FlightYSpeed"])], flag=x.get("RtkFlag"))
    with Pool(8) as P: P.map(conv, sorted(Path("/data").glob("*_MS_G.TIF")))
    json.dump(M, open(W/"meta.json", "w")); g = [f"g/{Path(k).name[:-6]}.png" for k in M]
    wr = lambda n, v: open(W/f"lists/{n}.txt", "w").write("\n".join(v)+"\n")
    wr("rgb", M); wr("g", g); wr("all", list(M)+g); wr("nadir", [k for k in M if M[k]["pitch"] < -80])
    open(W/"cam_rgb.txt", "w").write(",".join(map(repr, DJI_RGB))); open(W/"cam_g.txt", "w").write(",".join(map(repr, G)))
    print(len(M), "RGB,", sum(m["pitch"] > -80 for m in M.values()), "oblique, RTK flags", {m["flag"] for m in M.values()})
else:
    M = json.load(open(W/"meta.json")); ref = M[min(M)]["lla"]; out = W/"db"/sys.argv[2]; shutil.copy(W/"base.db", out); con = sqlite3.connect(out); con.execute("delete from pose_priors"); n = 0
    for i, name, cid in con.execute("select image_id, name, camera_id from images").fetchall():
        if name in M:
            con.execute("insert into pose_priors values (?,?,?,?,?,?,?,?)", (i, i, cid, 0, enu(*M[name]["lla"], ref).astype("<f8").tobytes(), np.diag(np.square(M[name]["sigma"])).astype("<f8").tobytes(), np.full(3, np.nan).tobytes(), 1)); n += 1; rc = cid
    if sys.argv[3] == "block": con.execute("update cameras set params=? where camera_id=?", (np.array(BLOCK, "<f8").tobytes(), rc))
    con.commit(); print(out.name, n, "priors")
