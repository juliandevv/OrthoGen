"""A flight from meta.json for COLMAP (as site2_prep.py, RGB only).   site_prep.py <site> init   |   site_prep.py <site> db"""
import sys, json, shutil, sqlite3
from pathlib import Path
import numpy as np
from common import lla_to_enu
site = sys.argv[1]; M = json.load(open("/w/meta.json"))[site]; W = Path("/w")/site; names = sorted(M); ref = M[names[0]]["lla"]
if sys.argv[2] == "init":
    W.mkdir(exist_ok=True); root = Path(M[names[0]]["p"]).parent
    (W/"rgb.txt").write_text("\n".join(Path(M[k]["p"]).name for k in names)+"\n"); (W/"cam.txt").write_text(",".join(map(repr, json.load(open("/colmap/start.json"))["opencv"]))); (W/"dir.txt").write_text(str(root)[2:])
else:
    shutil.copy(W/"base.db", W/"run.db"); con = sqlite3.connect(W/"run.db"); con.execute("delete from pose_priors")
    for i, n, c in con.execute("select image_id, name, camera_id from images").fetchall():
        m = M[n[:-6]]; con.execute("insert into pose_priors values (?,?,?,?,?,?,?,?)", (i, i, c, 0, lla_to_enu(*m["lla"], ref).astype("<f8").tobytes(), np.diag(np.square(m["sigma"])).astype("<f8").tobytes(), np.full(3, np.nan).tobytes(), 1))
    con.commit()
