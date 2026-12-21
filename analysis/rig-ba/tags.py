"""Shutter types and RGB focus setting per flight (tags only)."""
import json, collections
from pathlib import Path
from match_bands import xmp
M = {s: [Path(m["p"]) for m in f.values()] for s, f in json.load(open("/w/meta.json")).items()}; M["corteva"] = sorted(Path("/data").glob("*_D.JPG"))
for s, L in M.items():
    X = [xmp(p) for p in L[::max(1, len(L)//40)]]; print(s, L[0].name[4:16], {k: collections.Counter(x.get(k) for x in X).most_common(5) for k in ("ShutterType", "FocusDistance", "ShutterCount")})
