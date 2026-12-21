"""Is the delay a constant on top of the logged gap, or a multiple of it?  Captures whose logged gap isn't about 27 ms, scored both ways."""
from rs import *
L = json.load(open("/w/results/rs_bands.json"))
for s in SITES:
    D, _ = load_site(s); q = np.array(L[s+" T"]["lens"]["G"]); odd = [r for r in D if abs(r["dt"]-.027) > .0025]; print(s, len(D), "captures, odd gaps:", len(odd))
    for r in odd: print("  gap %.1f ms, speed %.1f m/s: p95 with gap x1.97 / gap + 26.6 ms / 53.6 ms whatever is logged:" % (r["dt"]*1e3, np.linalg.norm(r["v"])), *[score([r], dict(q={None: q}, D=d, T=.0285))[:2] for d in (None, .0266, .0536-r["dt"])])
