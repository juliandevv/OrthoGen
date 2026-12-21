"""Does a rolling-shutter term help?  Green to RGB: per flight, all flights together, and carried to a flight it wasn't fitted on.   rs_test.py [sites]  -> /w/results/rs_test.json"""
import sys
from rs import *
from multiprocessing import Pool
V = {"now: gap x1.97, T=0": dict(free=("lens",)), "gap free, T=0": dict(free=("lens", "D")), "gap x1.97, T free": dict(free=("lens", "T")), "gap free, T free": dict(), "gap, T and turning free": dict(rate=True)}
def job(a):
    lab, v, tr, te = a; M = fit(tr, "G", **{"Dfix": None, **v}); return lab, dict(D_ms=None if M["D"] is None else round(M["D"]*1e3, 1), T_ms=round(M["T"]*1e3, 1), sd_ms=[round(s*1e3, 2) for s in M["sd"]], fit_px=round(M["rms"], 3), aspect={str(k): round(float(q[1])*1e3, 2) for k, q in M["q"].items()}, f={str(k): round(float(q[0])*1e3, 2) for k, q in M["q"].items()},
        held_out={s: score([r for r in te if r["site"] == s], M, v.get("rate", False)) for s in sorted({r["site"] for r in te})}, slow={s: score(z, M, v.get("rate", False)) for s in sorted({r["site"] for r in te}) if (z := [r for r in te if r["site"] == s and np.linalg.norm(r["v"]) < 3+7*(s == "site3")])})
if __name__ == "__main__":
    sites = sys.argv[1:] or SITES
    with Pool(12) as p:
        D = dict(zip(sites, [a[0] for a in p.map(load_site, sites)])); tr = {s: D[s][::2] for s in D}; te = {s: D[s][1::2] for s in D}; J = {}
        for s in D: J.update({f"{s} | {k}": (v, tr[s], te[s]) for k, v in V.items()})
        A = sum(tr.values(), []); B = sum(te.values(), [])
        J.update({f"all, one lens | {k}": (v, A, B) for k, v in V.items()}); J.update({f"all, lens per flight | {k}": (dict(v, per_site=True), A, B) for k, v in V.items()})
        for s in D: J.update({f"carried to {s} | {k}": (v, sum((D[t] for t in D if t != s), []), te[s]) for k, v in list(V.items())[:4]})
        out = {}
        for k, v in p.imap(job, [(k, *v) for k, v in J.items()], chunksize=1): out[k] = v; print(k, "|", json.dumps({a: b for a, b in v.items() if a not in ("aspect", "f")}), "aspect", v["aspect"], flush=True)
    json.dump(out, open("/w/results/rs_test.json", "w"), indent=1)
