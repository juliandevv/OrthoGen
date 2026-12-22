"""RTK position priors into COLMAP's database, and the list of image pairs worth matching.   priors.py [hold]
hold: also set the camera to the usual lens in calib.json (flights without oblique frames)."""
import sqlite3, sys
from lib import *
F = load("frames.json"); C = F["captures"]; N = list(C); fr = Frame(F["ref"], F["epsg"]); P = fr.from_lla([C[n]["lla"] for n in N]); by = {C[n]["rgb"]: i for i, n in enumerate(N)}; h = F["height"]
con = sqlite3.connect(W/"db.db"); con.execute("delete from pose_priors"); k = 0
for iid, name, cid in con.execute("select image_id, name, camera_id from images").fetchall():
    c = C[N[by[name]]]
    if c["fixed"]: con.execute("insert into pose_priors values (?,?,?,?,?,?,?,?)", (iid, iid, cid, 0, P[by[name]].astype("<f8").tobytes(), np.diag(np.square(c["sigma"])).astype("<f8").tobytes(), np.full(3, np.nan).tobytes(), 1)); k += 1
con.execute("update cameras set params=?", (np.array(F["hold"] if "hold" in sys.argv else F["colmap_start"], "<f8").tobytes(),)); con.commit()
# pairs: the 40 nearest nadir frames whose footprints overlap; an oblique frame looks up to 2 heights away, in a direction we don't trust
ob = np.array([C[n]["oblique"] for n in N]); D = np.linalg.norm(P[:, None, :2]-P[None, :, :2], axis=2); pairs = set()
for i in range(len(N)):
    for j in np.argsort(D[i])[1:]:
        if len(N) > 100 and not (D[i, j] < 2.2*h if ob[i] or ob[j] else D[i, j] < 1.2*h and (D[i] < D[i, j]).sum() <= 40): continue
        pairs.add((min(i, j), max(i, j)))
(W/"pairs.txt").write_text("\n".join(f"{C[N[a]]['rgb']} {C[N[b]]['rgb']}" for a, b in sorted(pairs))+"\n"); print(k, "priors;", len(pairs), "pairs of", len(N)*(len(N)-1)//2)
