"""Hardware enables that the netlist simulation does not model, checked in the decoded image (the original passes; v8 did not: its
fast-mode flip-flops had a dead clock, docs/log.md).   usage: audit.py ORIGINAL.fasm NEW.fasm   exit 1 if anything is wrong
1 every clock leaf has its row buffer enabled, in its own tile or in the neighbour it takes the clock from
2 the control bits of each slice with new flip-flops form a combination the original also uses
3 each new RAM has every bit that all the original's block RAMs have, except those of the output register, which the new ones do not use
4 every RAM address taken from the cascade has CASCOUT_*_ACTIVE set in the tile it comes from (v8 to v10 did not: I and half of Q were stale)
5 connection types the original never uses (listed, not an error)"""
import collections, json, os, re, sys
DB = os.environ.get("PRJXRAY_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../tools/prjxray-db/artix7")); g = json.load(open(DB + "/xc7a50t/tilegrid.json")); at = {(v["grid_x"], v["grid_y"]): k for k, v in g.items()}
def load(p): return {l.split("#")[0].strip() for l in open(p) if l.strip() and l[0] != "#"}
o, m = map(load, sys.argv[1:3]); new = m - o; bad = []
def leaves(S):
    n = 0
    for f in S:
        q = re.match(r"(HCLK_([LR])\w*_X\d+Y\d+)\.HCLK_LEAF_CLK_B_\w+\.HCLK_CK_(BUFHCLK|OUTIN_[LR])(\d+)$", f)
        if not q: continue
        t, side, w, k = q[1], q[2], q[3], int(q[4]); n += 1
        if w != "BUFHCLK":                                          # OUTIN_R4..7 = BUFHCLK8..11 of the L tile on the left; OUTIN_L0..7 = BUFHCLK0..7 of the R tile on the right
            t = at[g[t]["grid_x"] + (1 if side == "L" else -1), g[t]["grid_y"]]; k = k if side == "L" else k + 4 if k > 3 else None
        if k is not None and "%s.ENABLE_BUFFER.HCLK_CK_BUFHCLK%d" % (t, k) not in S: yield "no clock buffer: %s needs BUFHCLK%d enabled in %s" % (f, k, t)
    print("clock leaves checked:", n)
b0 = list(leaves(o)); assert not b0, b0; bad += leaves(m)
def slices(S):
    r = collections.defaultdict(set)
    for f in S:
        q = re.match(r"(CLBL[LM]_[LR]_X\d+Y\d+\.SLICE[LM]_X\d)\.(.*)", f)
        if q: r[q[1]].add(q[2])
    return r
A, B = slices(o), slices(m); ctl = lambda s: tuple(sorted(x for x in s if x in ("NOCLKINV", "CLKINV", "FFSYNC", "LATCH", "CEUSEDMUX", "SRUSEDMUX"))); isff = lambda s: any("FFMUX" in x or x.endswith(("FF.ZINI", "FF.ZRST")) for x in s)
known = collections.Counter(ctl(s) for s in A.values() if isff(s)); mine = collections.defaultdict(list)
for k, s in B.items():
    if isff(s) and s != A.get(k): mine[ctl(s)].append(k)
for c, l in mine.items():
    print("slices with new flip-flops: %d with %s, used %d times in the original" % (len(l), "+".join(c) or "nothing", known[c]))
    if not known[c]: bad.append("control bits never seen in the original: %s in %s" % (c, l[:3]))
def rams(S):
    r = collections.defaultdict(set)
    for f in S:
        q = re.match(r"(BRAM_[LR]_X\d+Y\d+\.RAMB18_Y[01])\.(.*)", f)
        if q: r[q[1]].add(q[2])
    return {k: v for k, v in r.items() if "IN_USE" in v}
A, B = rams(o), rams(m); norm = lambda s: {x for x in s if not re.match(r"INITP?_|ZINIT|INIT|ZSRVAL|SRVAL", x)}; every = set.intersection(*map(norm, A.values())) - {"DOA_REG", "DOB_REG", "ZINV_REGCLKARDRCLK", "ZINV_REGCLKB"}
for k in sorted(set(B) - set(A)):
    miss = every - norm(B[k]); print("new RAM", k, "ok" if not miss else "lacks " + " ".join(sorted(miss)), "| never in the original:", sorted(norm(B[k]) - set().union(*map(norm, A.values()))) or "none")
    if miss: bad.append("RAM %s lacks %s" % (k, miss))
def cascades(S):
    n = 0
    for f in S:
        q = re.match(r"(BRAM_[LR]_X\d+Y)(\d+)\.BRAM_ADDR(ARD|BWR)ADDR[LU]\d+\.BRAM_CASCIN(TOP|BOT)_", f)
        if q:
            n += 1; t = "%s%d" % (q[1], int(q[2]) + (5 if q[4] == "TOP" else -5))
            if "%s.CASCOUT_%s_ACTIVE" % (t, q[3]) not in S: yield "address cascade off: %s needs CASCOUT_%s_ACTIVE in %s" % (f, q[3], t)
    print("cascaded RAM addresses checked:", n)
b0 = list(cascades(o)); assert not b0, b0; bad += cascades(m)
kind = lambda f: re.sub(r"_X\d+Y\d+\.", ".", f, count=1); seen = {kind(f) for f in o}; odd = collections.Counter(kind(f) for f in new if "INIT" not in f and kind(f) not in seen)
print("feature types new to this image: %d of %d: %s" % (len(odd), len({kind(f) for f in new}), dict(odd.most_common(25))))
print("\n".join("WRONG: " + b for b in bad) or "AUDIT OK"); sys.exit(bool(bad))
