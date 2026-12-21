"""Names whose RTK prior is left out.  withhold.py fold <0-4>  |  withhold.py keep5   (run in work/colmap_60)"""
import sys, random
names = open("lists/all.txt").read().split()
if sys.argv[1] == "fold":                       # 5 folds of 12, stratified so each has 1-2 obliques
    ob, na = names[-7:], names[:-7]
    r = random.Random(60); r.shuffle(ob); r.shuffle(na)
    print(",".join(sorted((na + ob)[int(sys.argv[2])::5])))
else:                                           # keep only 5 priors: four block corners and a centre frame
    keep = ("_0189_", "_0117_", "_0247_", "_0176_", "_0205_")
    print(",".join(n for n in names if not any(k in n for k in keep)))
