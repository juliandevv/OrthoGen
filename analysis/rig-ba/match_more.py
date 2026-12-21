"""Band matches for the captures that band_60 skipped: match_more.py <site> [every nth fast frame].  -> /w/m_<site>.npz (band_60's captures included)"""
import json, sys, time, glob
import numpy as np
from pathlib import Path
from multiprocessing import Pool
from match_bands import one
if __name__ == "__main__":
    site, step = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1; M = json.load(open("/w/meta.json"))[site]; t = time.time()
    old = [r for r in np.load(glob.glob(f"/band/m_{site}_*.npz")[0], allow_pickle=True)["R"] if "error" not in r]; have = {r["stem"] for r in old}
    todo = [(k, m) for k, m in sorted(M.items()) if m["pitch"] < -80 and k not in have]; med = np.median([np.hypot(*m["v"]) for _, m in todo])
    todo = [(str(Path(m["p"]).parent if Path(m["p"]).parent.name != "jpg_files" else Path(m["p"]).parent.parent), k) for i, (k, m) in enumerate(todo) if i % step == 0 or np.hypot(*m["v"]) < .93*med]
    with Pool(9) as p: new = p.map(one, todo, chunksize=1)
    ok = [r for r in new if "error" not in r]; print(site, len(ok), "new of", len(todo), [r["error"] for r in new if "error" in r][:2], round(time.time()-t), "s")
    np.savez_compressed(f"/w/m_{site}.npz", R=np.array(sorted(old+ok, key=lambda r: r["stem"]), dtype=object))
