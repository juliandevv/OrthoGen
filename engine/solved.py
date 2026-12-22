"""COLMAP's model -> solve.json, with the checks a wrong solve must not get past.   solved.py [hold]      exit 3: lens not credible"""
import sys
from lib import *
F = load("frames.json"); C = F["captures"]; M = max((read_model(d) for d in (W/"sparse").iterdir() if (d/"images.bin").exists()), key=lambda m: len(m["shots"]))
assert M["model"] == 4, "expected COLMAP's OPENCV camera"
by = {c["rgb"]: n for n, c in C.items()}; shots = {by[k]: v for k, v in sorted(M["shots"].items())}; fr = Frame(F["ref"], F["epsg"]); p = M["params"]; f0 = F["hold"][0]
d = np.array([v[1]-fr.from_lla(C[n]["lla"])[0] for n, v in shots.items() if C[n]["fixed"]])*100; lost = [n for n in C if n not in shots]
q = dict(captures=len(C), solved=len(shots), oblique_solved=sum(C[n]["oblique"] for n in shots), nadir_lost=[n for n in lost if not C[n]["oblique"]], points=len(M["pts"]), track_mean=round(float(M["track"].mean()), 2),
         reprojection_px=round(float((M["err"]*M["track"]).sum()/M["track"].sum()), 3), focal_px=[round(v, 1) for v in p[:2]], principal_point_px=[round(v, 1) for v in p[2:4]], focal_held="hold" in sys.argv,
         focal_minus_dji_px=round(p[0]-F["cams"]["RGB"]["fx"], 1), focal_minus_usual_px=round(p[0]-f0, 1), ground_error_if_usual_is_right_cm=round((p[0]-f0)/f0*F["height"]*100, 1),
         camera_minus_rtk_cm=dict(mean=d.mean(0).round(2), std=d.std(0).round(2), max=np.abs(d).max(0).round(1)))
print(json.dumps(q, indent=1, default=lambda a: a.tolist()))
dump(dict(cam=camera(p), stats=q, shots={n: dict(R=v[0], C=v[1], oblique=C[n]["oblique"]) for n, v in shots.items()}), "solve.json")
# 1 px of focal length moves the ground by height/3706: 10 px is 13 cm at 50 m. Four flights gave 3703 to 3710 px; 3705 is taken as usual.
if abs(p[0]-f0) > 10 or abs(p[1]-p[0]) > 5: print("BAD FOCAL LENGTH"); sys.exit(3)
assert len(shots) >= .9*len(C), f"only {len(shots)} of {len(C)} frames solved"
