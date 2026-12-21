"""Match scores of unrelated tiles (chance level) against real pairs, to set MIN_PEAK and MIN_RATIO.

    bash analysis/ortho-metric/run.sh analysis/ortho-metric/chance_level.py <ortho.tif>
"""
import json, sys
from multiprocessing import Pool
import numpy as np
import measure_align as M


def unrelated(a):
    (x, y), (u, v) = a
    r, m = M.read(M._src, x, y, M.SEARCH), M.read(M._src, u, v, M.SEARCH)
    return [M.match(M.centre(M.edges(r[j - 1]), M.SEARCH), M.edges(m[i - 1]))[2:4] for i, j in M.PAIRS.values()]


if __name__ == "__main__":
    path = sys.argv[1]
    xy, rows = M.measure(path)
    good = np.flatnonzero((rows[:, :, 4] > 0).all(1))
    rng = np.random.default_rng(0)
    pairs = [(xy[i], xy[j]) for i, j in rng.choice(good, (2400, 2)) if np.hypot(*(xy[i] - xy[j])) > 1200]
    with Pool(12, M._open, (path,)) as p:
        n = np.array(p.map(unrelated, pairs, chunksize=16))
    res = {}
    for k, b in enumerate(M.PAIRS):
        s, q, r = n[:, k, 0], n[:, k, 0] / n[:, k, 1], rows[good, k]
        res[b] = {"unrelated_pairs": len(s), "accepted": int(((s >= M.MIN_PEAK) & (q >= M.MIN_RATIO)).sum()),
                  "peak_p50_p99_max": np.percentile(s, (50, 99, 100)).round(3).tolist(),
                  "ratio_p50_p99_max": np.percentile(q, (50, 99, 100)).round(3).tolist(),
                  "real_peak_p1_p5_p50": np.percentile(r[:, 2], (1, 5, 50)).round(3).tolist(),
                  "real_ratio_p1_p5_p50": np.percentile(r[:, 2] / r[:, 3], (1, 5, 50)).round(3).tolist()}
        print(b, res[b])
    json.dump(res, open("chance_level.json", "w"), indent=1)
