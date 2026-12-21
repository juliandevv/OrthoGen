"""Does one fixed homography per band map MS onto RGB on every capture? (Green band, 2026-12-21)

For each capture: undistort RGB and MS_G with DewarpData, warp RGB into the MS grid with the
factory DewarpHMatrix, match with SIFT and fit the true MS->RGB homography. Then compare every
nadir capture's homography with the median one. Findings: docs/pipeline/band-geometry.md

    python analysis/band-geometry/fixed_offset.py --summary   # from the saved fixed_offset.json
    python analysis/band-geometry/fixed_offset.py [STEP]      # refit every STEP-th capture

Needs numpy and OpenCV (the ODX Python has both). 60 captures take about 75 s with 3 workers.
Only a full refit (STEP 1) rewrites fixed_offset.json. H is in undistorted full-res pixels.
"""
import sys, re, json, time
from pathlib import Path
from multiprocessing import Pool
import numpy as np, cv2

D = Path(__file__).resolve().parents[2] / "subset_test"
OUT = Path(__file__).with_suffix(".json")
OBLIQUE_FROM = "0385"   # captures 0385-0391 are the 45-degree oblique pass

def xmp(p):
    b = open(p, 'rb').read(400000 if str(p).endswith('JPG') else -1)
    i = b.find(b'<x:xmpmeta'); s = b[i:b.find(b'</x:xmpmeta>', i)].decode('utf8', 'replace')
    return dict(re.findall(r'drone-dji:(\w+)="([^"]*)"', s))

def intr(x, w, h):
    v = [float(a) for a in x['DewarpData'].split(';')[1].split(',')]
    return np.array([[v[0],0,w/2+v[2]],[0,v[1],h/2+v[3]],[0,0,1]]), np.array(v[4:9])

def sec(x):
    h, m, s = x['UTCAtExposure'].split('T')[1].split(':'); return int(h)*3600+int(m)*60+float(s)

def n8(a):
    a = a.astype(np.float32); lo, hi = np.percentile(a[::8, ::8], (1, 99))
    return cv2.createCLAHE(3.0, (8, 8)).apply(np.clip((a-lo)/(hi-lo)*255, 0, 255).astype(np.uint8))

def one(stem):
    cv2.setNumThreads(1)
    rp, mp = D/f"{stem}_D.JPG", D/f"{stem}_MS_G.TIF"
    xr, xm = xmp(rp), xmp(mp)
    rgb = cv2.imread(str(rp), cv2.IMREAD_REDUCED_COLOR_2)[:, :, 1].copy()
    ms = cv2.imread(str(mp), -1); h, w = ms.shape
    Kr, dr = intr(xr, 5280, 3956); Km, dm = intr(xm, w, h)
    H0 = np.array([float(a) for a in xm['DewarpHMatrix'].split(',')]).reshape(3, 3)
    # half-res output grid; maps computed every 8th px then upsampled (smooth fields)
    hw, hh = w//2, h//2; st = 8
    gx, gy = np.meshgrid(np.arange(0, hw+st, st, dtype=np.float64), np.arange(0, hh+st, st, dtype=np.float64))
    g = np.stack([gx, gy], -1).reshape(-1, 1, 2)*2 + 0.5            # full-res MS px
    def dist(pts, K, d, scale):
        r = np.c_[(pts[:, 0]-[K[0,2], K[1,2]])/[K[0,0], K[1,1]], np.ones(len(pts))]
        m = cv2.projectPoints(r, np.zeros(3), np.zeros(3), K, d)[0].reshape(gx.shape+(2,))
        return ((m+0.5)/scale-0.5).astype(np.float32)
    M = np.array([[1/st, 0, 0], [0, 1/st, 0]], np.float32)
    def up(m): 
        mx, my = np.meshgrid(np.arange(hw, dtype=np.float32)/st, np.arange(hh, dtype=np.float32)/st)
        return cv2.remap(m, mx, my, cv2.INTER_LINEAR)
    A = n8(cv2.remap(cv2.GaussianBlur(rgb, (0, 0), 0.8), up(dist(cv2.perspectiveTransform(g, H0), Kr, dr, 2)), None, cv2.INTER_LINEAR))
    B = n8(cv2.remap(cv2.GaussianBlur(ms, (0, 0), 0.8), up(dist(g, Km, dm, 1)), None, cv2.INTER_LINEAR))
    s = cv2.SIFT_create(3000); ka, da = s.detectAndCompute(A, None); kb, db = s.detectAndCompute(B, None)
    good = [a for a, b in cv2.BFMatcher().knnMatch(db, da, k=2) if a.distance < .8*b.distance]
    pm = (np.float64([kb[a.queryIdx].pt for a in good])*2+0.5).reshape(-1, 1, 2)
    pr = cv2.perspectiveTransform((np.float64([ka[a.trainIdx].pt for a in good])*2+0.5).reshape(-1, 1, 2), H0)
    H, inl = cv2.findHomography(pm, pr, cv2.USAC_MAGSAC, 3.0); inl = inl.ravel() > 0
    if len(good) < 20 or H is None: raise RuntimeError(stem)
    c = cv2.perspectiveTransform(np.array([[[w/2, h/2]]], float), H)[0, 0]
    c0 = cv2.perspectiveTransform(np.array([[[w/2, h/2]]], float), H0)[0, 0]
    lat = float(xr['GpsLatitude']); mlat = 111132.0; mlon = 111320*np.cos(np.radians(lat))
    dE = (float(xm['GpsLongitude'])-float(xr['GpsLongitude']))*mlon; dN = (float(xm['GpsLatitude'])-lat)*mlat
    yaw = np.radians(float(xr['GimbalYawDegree']))
    fwd = dN*np.cos(yaw)+dE*np.sin(yaw); right = -dN*np.sin(yaw)+dE*np.cos(yaw)
    return dict(stem=stem, inl=int(inl.sum()), dt=sec(xm)-sec(xr), dx=c[0]-c0[0], dy=c[1]-c0[1],
                fwd=fwd, right=right, yaw=float(xr['GimbalYawDegree']), roll=float(xr['FlightRollDegree']),
                pitch=float(xr['FlightPitchDegree']), H=H.tolist(), f=Kr[0,0],
                gp=float(xr['GimbalPitchDegree'])-float(xm['GimbalPitchDegree']),
                gy=(float(xr['GimbalYawDegree'])-float(xm['GimbalYawDegree'])) % 360 - 180,
                vx=float(xr['FlightXSpeed']), vy=float(xr['FlightYSpeed']))

def summary(R):
    print(len(R), 'captures; SIFT inliers min/median', min(r['inl'] for r in R), np.median([r['inl'] for r in R]))
    g = [r for r in R if r['stem'][-4:] < OBLIQUE_FROM]
    for a in ('dx', 'dy'):
        v = np.array([r[a] for r in g])
        print(f"nadir ({len(g)}) centre offset from the factory matrix, {a}: median {np.median(v):.2f} px, sd {v.std():.2f}")
    P = np.array([[200, 200, 1], [2392, 200, 1], [200, 1744, 1], [2392, 1744, 1], [1296, 972, 1]], float).T
    Q = np.array([(lambda q: (q[:2]/q[2]).T)(np.array(r['H']) @ P) for r in g])
    d = np.linalg.norm(Q-np.median(Q, 0), axis=2)
    print('deviation from one fixed H, RGB px: centre median %.2f p95 %.2f | corners median %.2f p95 %.2f max %.2f' % (
        np.median(d[:, 4]), np.percentile(d[:, 4], 95), np.median(d[:, :4]), np.percentile(d[:, :4], 95), d[:, :4].max()))
    H, _ = cv2.findHomography(P[:2].T, np.median(Q, 0))
    print('fixed H (MS_G -> RGB, undistorted px):', np.array2string(H, separator=', ', formatter={'float': '{:.8g}'.format}))
    for r in R:
        if r['stem'][-4:] >= OBLIQUE_FROM: print('oblique', r['stem'][-4:], 'dx %.1f dy %.1f' % (r['dx'], r['dy']))


if __name__ == '__main__':
    if '--summary' in sys.argv:
        summary(json.loads(OUT.read_text())); sys.exit()
    step = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    stems = sorted(p.name[:-6] for p in D.glob('*_D.JPG'))[::step]
    t = time.time()
    with Pool(3) as p: R = p.map(one, stems, chunksize=1)
    print(f'{time.time()-t:.0f} s')
    if step == 1: OUT.write_text(json.dumps(R))
    summary(R)
