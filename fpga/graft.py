"""I/Q streamer for 100 and 200 kHz (fpga/stream.v, mapped by yosys to stream.json) added to the SDR image V01-04. Register 0x2E bit 13 turns it on,
bit 12 selects the fast link and bit 14 samples of 16 bits. All are 0 at power-up and then every changed LUT computes the original function.
Bits 11 and 10 choose the clock and data timing on the pins.
No original flip-flop or RAM changes, and one wire: the one to the scope link's clock pin now passes through a new LUT. 12 LUTs get one or two more inputs: 4 of the link speed, the data and clock-enable LUTs of the
three pins of the scope link, 1 for the frame event, 1 for the change of trace bank.   usage: graft.py OUT.bin [stream.json]"""
import json, math, os, random, re, sys
if os.environ.get("PYTHONHASHSEED") != "0": os.environ["PYTHONHASHSEED"] = "0"; os.execv(sys.executable, [sys.executable] + sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fabric import *
import fabric as F, fast
m = json.load(open(sys.argv[2] if len(sys.argv) > 2 else "out/stream.json"))["modules"]["stream"]
# ---- netlist: atoms = one LUT and/or one flip-flop
init = {b: v for n in m["netnames"].values() if "init" in n["attributes"] for b, v in zip(n["bits"], n["attributes"]["init"][::-1])}
luts, ffs = {}, {}
for n, c in m["cells"].items():
    p = c["connections"]
    if c["type"] == "$lut": luts[p["Y"][0]] = (p["A"], int(c["parameters"]["LUT"], 2))
    elif c["type"] == "$_NOT_": luts[p["Y"][0]] = (p["A"], 1)
    else: assert c["type"] in ("$_DFF_P_", "$_DFFE_PP_"), c["type"]; ffs[p["Q"][0]] = (p["D"][0], p["C"][0], p.get("E", [None])[0]); assert init.get(p["Q"][0], "0") != "1"
P = {n: v["bits"] for n, v in m["ports"].items()}; dclk = P["dclk"][0]
atoms, eaten = [], set()                    # (lut output or None, ff output or None, key)
for q, (d, c, e) in ffs.items():
    own = d in luts and d not in eaten
    if own: eaten.add(d)
    atoms.append((d if own else None, q, (c, e)))
atoms += [(y, None, None) for y in luts if y not in eaten]
print("%d LUTs, %d flip-flops, %d slots, control sets %s" % (len(luts), len(ffs), len(atoms), collections.Counter(a[2] for a in atoms if a[2])), file=sys.stderr)
RAM = ["RAMB18_" + k for k in ("X0Y18", "X0Y19", "X0Y20", "X0Y21")]
for r in RAM: assert not any(k.startswith(("RAMB18_Y%d." % (int(r.split("Y")[1]) % 2), "RAMB36.")) and "IN_USE" in k for k in feats.get(pinw[r][0], ())), r + " in use"
# ---- fixed ends
cb = {4 * (r - 50) + "ABCD".index(l): "SLICE_X14Y%d/%sFF" % (r, l) for r in range(50, 55) for l in "ABCD"}
LI = ["X1Y26", "X0Y34", "X1Y34", "X2Y26"]; LQ = ["X1Y36", "X2Y34", "X1Y24", "X0Y48"]
def srcbit(L, n):
    s, b = L[n // 9], n % 9; up = s[:3] + str(int(s[3:]) + 1); cell, p = ("RAMB18_" + s, "DIPADIP0") if b == 8 else ("RAMB18_" + (up if b & 1 else s), "DIADI%d" % (b >> 1))
    return orig(cell, p)
BIT10, BIT11 = "SLICE_X10Y71/AFF", "SLICE_X10Y71/BFF"       # of register 0x2E, found with fpga/bits_main.cpp
ext = {P["strobe"][0]: orig("SLICE_X5Y124/AFF"), P["en"][0]: orig("SLICE_X14Y77/AFF"), P["tu"][0]: orig("SLICE_X10Y79/AFF"), P["wd"][0]: orig("SLICE_X10Y79/BFF"), P["cl"][0]: orig(BIT11), P["dl"][0]: orig(BIT10), P["ck"][0]: orig("SLICE_X12Y49/AFF")}
R18 = cut("SLICE_X12Y49/AFF")               # the wire to the clock pin of the scope link goes through one new LUT
DAT = "SLICE_X12Y48/ALUT"
for k in range(5): n_ = C[DAT]["pins"]["I%d" % k][0]; ext[P["n5"][k]] = ("orig", n_, *nl["nets"][n_]["drivers"][0].rsplit(".", 1))
FAST = {"SLICE_X14Y50/ALUT": 0, "SLICE_X14Y50/BLUT": 0, "SLICE_X14Y50/CLUT": 0, "SLICE_X15Y50/CLUT": 2}; EV = ("SLICE_X31Y112", 1); BANK = ("SLICE_X34Y53", 1)     # LUT: free input
for k in range(22): ext[P["i"][k]] = srcbit(LI, k + 8); ext[P["q"][k]] = srcbit(LQ, k + 8)
for k in range(17): ext[P["c"][k]] = orig(cb[k + 3])
bram_in = collections.defaultdict(list); bram_out = {}
for k in range(11):
    for r in RAM: bram_in[P["wa"][k]].append((r, "ADDRARDADDR%d" % (k + 3))); bram_in[P["ra"][k]].append((r, "ADDRBWRADDR%d" % (k + 3)))
for k in range(36): r, i = RAM[k // 9], k % 9; bram_in[P["di"][k]].append((r, "DIPADIP0" if i == 8 else "DIADI%d" % i)); bram_out[P["dout"][k]] = (r, "DOPBDOP0" if i == 8 else "DOBDO%d" % i)
for r in RAM: bram_in[P["we"][0]].append((r, "ENARDEN"))
# ---- placement: anneal the wire length over the free slices
free = [s for s in pinw if s.startswith("SLICE") and not any(k.startswith(N.fasm_site_prefix(pinw[s][1], s) + ".") and not k.endswith(("NOCLKINV", "PRECYINIT.C0")) for k in feats.get(pinw[s][0], ()))]
xy = lambda s: tuple(map(int, re.match(r"SLICE_X(\d+)Y(\d+)", s).groups()))
PINS = ["CLK", "CE"] + [a + str(k) for a in "ABCD" for k in range(1, 7)] + [a + x for a in "ABCD" for x in ("", "Q")]
near = sorted((s for s in free if xy(s)[0] < 32 and not any(pin(s, p) in used for p in PINS)), key=lambda s: abs(xy(s)[1] - 50) + abs(xy(s)[0] - 9))[:int(os.environ.get("SITES", 100))]
txy = lambda s: db.xy[db.tidx[pinw[s][0]]]
def oxy(o): return txy(C[o[2]]["site"])
users = collections.defaultdict(set); fixed = collections.defaultdict(list)     # net bit -> atoms, fixed points
for a, (y, q, key) in enumerate(atoms):
    if y: users[y].add(a); [users[b].add(a) for b in luts[y][0] if isinstance(b, int)]
    if q: users[q].add(a); users[ffs[q][0]].add(a) if isinstance(ffs[q][0], int) else 0
    if key and key[1] is not None: users[key[1]].add(a)
for b, o in ext.items(): fixed[b].append(oxy(o))
for b, l in bram_in.items(): fixed[b] += [txy(r) for r, _ in l]
for b, (r, _) in bram_out.items(): fixed[b].append(txy(r))
PADS = {"SLICE_X12Y49/ALUT": (1, "sck", 2, 0), "SLICE_X12Y49/BLUT": (1, None, None, 0), "SLICE_X5Y50/ALUT": (0, "act", 1, 1), "SLICE_X5Y50/BLUT": (0, None, None, 0), "SLICE_X12Y49/CLUT": (1, None, None, 0)}     # LUT: free input for own, value, its free input, inverted
for l_, (_, v, _, _) in PADS.items(): fixed[P["own"][0]].append(txy(l_.split("/")[0])); fixed[P[v][0]].append(txy(l_.split("/")[0])) if v else None
fixed[P["dx"][0]].append(txy("SLICE_X12Y48")); fixed[P["pin"][0]].append(db.xy[members[R18][0][0]]); fixed[P["fast"][0]].append(txy("SLICE_X14Y50")); fixed[P["ev"][0]].append(txy(EV[0])); fixed[P["hold"][0]].append(txy(BANK[0]))
drop = {P["clk"][0], dclk}; nets = [b for b in set(users) | set(fixed) if b not in drop and users[b]]; ofatom = collections.defaultdict(list)
for b in nets: [ofatom[a].append(b) for a in users[b]]
slots = [(s, l) for s in near for l in range(4)]; assert len(slots) >= len(atoms), "not enough free slices"
rnd = random.Random(int(os.environ.get("SEED", 1))); sxy = {s: txy(s) for s in near}
at, where, sk = {}, {}, {}; it = iter(near); cur = None; n = 4
for a in sorted((a for a in range(len(atoms)) if atoms[a][2]), key=lambda a: (atoms[a][2][0] != dclk, str(atoms[a][2]))):      # legal start: one control set per slice, dsp_clk first (no buffer for it above Y100), then the lone LUTs in the holes
    if atoms[a][2] != cur or n == 4: cur, n, s = atoms[a][2], 0, next(it)
    at[s, n] = a; where[a] = (s, n); n += 1
for a, t in zip([a for a in range(len(atoms)) if not atoms[a][2]], [t for t in slots if t not in at]): at[t] = a; where[a] = t
def legal(s): return not (xy(s)[1] > 99 and any((s, l) in at and atoms[at[s, l]][2] and atoms[at[s, l]][2][0] == dclk for l in range(4))) and len({atoms[at[s, l]][2] for l in range(4) if (s, l) in at and atoms[at[s, l]][2]}) < 2
assert len(where) == len(atoms) and all(map(legal, near)), 'no legal start'
calm = {b for q, (_, c, _) in ffs.items() if c == dclk for b in [q]} | {b for n in ("i", "q", "c", "n5", "wa", "ra", "di", "dout", "ia", "qa", "ib", "qb", "sl", "wide", "en", "tu", "wd") for b in m["netnames"][n]["bits"]} - set(m["netnames"]["e"]["bits"])      # not in a hurry
ces = {e for _, c, e in ffs.values() if e is not None and c != dclk}
NR = m["netnames"]["nr"]["bits"][0]
W = lambda b: .7 if b in calm else 12. if b in ces else 3. if b == NR else 7.
def hp(b):
    p = [sxy[where[a][0]] for a in users[b]] + fixed[b]; xs, ys = [x for x, _ in p], [y for _, y in p]; return W(b) * (max(xs) - min(xs) + max(ys) - min(ys))
cost = {b: hp(b) for b in nets}
T = 40.; steps = int(os.environ.get("STEPS", 400000))
for k in range(steps):
    T = 40 * (.05 / 40) ** (k / steps); a = rnd.randrange(len(atoms)); o = where[a]; t = slots[rnd.randrange(len(slots))]
    if t[0] == o[0]: continue
    b = at.get(t); at[t] = a; where[a] = t
    if b is None: del at[o]
    else: at[o] = b; where[b] = o
    if legal(t[0]) and legal(o[0]):
        ns = set(ofatom[a]) | set(ofatom[b] if b is not None else ()); new = {x: hp(x) for x in ns}; d = sum(new.values()) - sum(cost[x] for x in ns)
        if d <= 0 or rnd.random() < math.exp(-d / T): cost.update(new); continue
    at[o] = a; where[a] = o
    if b is None: del at[t]
    else: at[t] = b; where[b] = t
print("placed: %d slices, wire length %.0f" % (len({s for s, _ in at}), sum(cost.values())), file=sys.stderr)
# ---- bitstream contents and connections
L4 = "ABCD"; src = {}                       # net bit -> new source pin
for a, (y, q, key) in enumerate(atoms):
    s, l = where[a]
    if y: src[y] = (s, L4[l])
    if q: src[q] = (s, L4[l] + "Q")
src.update(bram_out); src.update(ext); name = lambda b: "n%s" % b
region = lambda s: (xy(s)[1] if s.startswith("SLICE") else int(s.split("Y")[1]) * 5 // 2) // 50
CLK = {("clk", 0): "BUFHCE_X0Y10", ("clk", 1): "BUFHCE_X0Y22", ("clk", 2): "BUFHCE_X0Y32", ("dclk", 0): "BUFHCE_X0Y9", ("dclk", 1): "BUFHCE_X0Y21"}
def clock(w, s, p): net("%s%d" % (w, region(s)), orig(CLK[w, region(s)], "O"), (s, p))
sinks_of = collections.defaultdict(list)
def conn(b, *k): net(name(b), src[b], *k); sinks_of[b].extend(k)
done = {}
for a, (y, q, key) in enumerate(atoms):
    s, l = where[a]
    if y:
        A, f = luts[y]; real = [(i, b) for i, b in enumerate(A) if isinstance(b, int)]; const = sum((b == "1") << i for i, b in enumerate(A) if not isinstance(b, int))
        lut(s, L4[l], lambda *v: f >> (const | sum(x << real[j][0] for j, x in enumerate(v))) & 1, len(real))
        for j, (_, b) in enumerate(real): conn(b, (s, L4[l] + str(j + 1)))
    else: lut(s, L4[l], lambda x: x, 1); conn(ffs[q][0], (s, L4[l] + "1"))
    if q:
        ff(s, L4[l])
        if s not in done:
            done[s] = 1; t, st, _ = pinw[s]; p = N.fasm_site_prefix(st, s) + "."; feat(t, p + "FFSYNC"); clock("dclk" if key[0] == dclk else "clk", s, "CLK")
            if key[1] is not None: feat(t, p + "CEUSEDMUX"); conn(key[1], (s, "CE"))
for b, k in bram_in.items(): conn(b, *k)
conn(P["pin"][0], ("node", R18))
def tie(ti, k, first):
    """A free bounce wire of the tile (undriven = 1) from which pin k can be reached."""
    for alt in [first] + ["%s_ALT%d" % (x, n) for x in ("BYP", "FAN") for n in range(8)]:
        v = node(ti, alt); st = [v]; seen = {v}
        if v in used: continue
        for _ in range(3):
            st = [x for n in st for x, _, ispin in adj(n) if (x == k or not ispin) and x not in seen and not seen.add(x)]
            if k in st: return v
    raise SystemExit("no tie for " + str(members[k][:2]))
for r in RAM:
    clock("clk", r, "CLKARDCLK"); clock("dclk", r, "CLKBWRCLK"); t, st, _ = pinw[r]; p = N.fasm_site_prefix(st, r) + "."
    for i in range(8):
        if "WEBWE%d" % i in pinw[r][2]: net("gnd", "gnd", (r, "WEBWE%d" % i))
    for f in ("IN_USE", "READ_WIDTH_A_9", "WRITE_WIDTH_A_9", "READ_WIDTH_B_9", "WRITE_WIDTH_B_9", "ZINV_CLKARDCLK", "ZINV_CLKBWRCLK", "ZINV_ENARDEN", "ZINV_ENBWREN", "RSTREG_PRIORITY_A_REGCE",
              "RSTREG_PRIORITY_B_REGCE", "WRITE_MODE_A_NO_CHANGE", "WRITE_MODE_B_NO_CHANGE"): feat(t, p + f)
    for i in range(18): feat(t, p + "ZSRVAL_A[%d]" % i); feat(t, p + "ZSRVAL_B[%d]" % i)
    for q, alt in [(x, "BYP_ALT4") for x in ("RSTRAMARSTRAM", "RSTRAMB", "RSTREGARSTREG", "RSTREGB")] + [(x, "FAN_ALT5") for x in ("REGCLKARDRCLK", "REGCLKB")]:
        k = pin(r, q)                       # inactive level 1, from a wire that stays undriven, as in the original RAMs
        if k in used: print("  %s.%s already tied by the original" % (r, q), file=sys.stderr); continue
        ti = [t for t, w in members[k] if db.ttype[t] in ("INT_L", "INT_R")][0]; v = tie(ti, k, alt)
        net("one_%s_%d" % (db.tiles[ti], v), ("node", v), (r, q)); vcc.add(v)
def mix(old, new, k):                       # input k chooses; neither function may depend on it
    for f in (old, new): assert all(f >> i & 1 == f >> (i ^ 1 << k) & 1 for i in range(64))
    return sum(((new if i >> k & 1 else old) >> i & 1) << i for i in range(64))
def nodep(f, k): return all(f >> i & 1 == f >> (i ^ 1 << k) & 1 for i in range(64))
speed = {c: v for c, v in fast.patches(C, 3).items() if c in FAST}; assert set(speed) == set(FAST)
luts6 = {c: mix(int(C[c]["params"]["INIT"]), v, FAST[c]) for c, v in speed.items()}
for c, k in FAST.items(): conn(P["fast"][0], (c.split("/")[0], c.split("/")[1][0] + str(k + 1)))
o = int(C[EV[0] + "/ALUT"]["params"]["INIT"]); luts6[EV[0] + "/ALUT"] = mix(o, 2 ** 64 - 1, EV[1]); conn(P["ev"][0], (EV[0], "A%d" % (EV[1] + 1)))
o = int(C[BANK[0] + "/ALUT"]["params"]["INIT"]); assert o == 0x5a5a5a5a5a5a5a5a; luts6[BANK[0] + "/ALUT"] = mix(o, 0xf0f0f0f0f0f0f0f0, BANK[1]); conn(P["hold"][0], (BANK[0], "A%d" % (BANK[1] + 1)))     # bank ^= wrap & ~hold
for c, (k, v, kv, neg) in PADS.items():      # own ? value (or 1 for the clock enables) : original
    f = int(C[c]["params"]["INIT"]); s, b = c.split("/"); assert nodep(f, k) and (v is None or nodep(f, kv)), c
    luts6[c] = sum(((1 if v is None else (i >> kv & 1) ^ neg) if i >> k & 1 else f >> i & 1) << i for i in range(64))
    conn(P["own"][0], (s, b[0] + str(k + 1))); conn(P[v][0], (s, b[0] + str(kv + 1))) if v else None
f = int(C[DAT]["params"]["INIT"]); assert nodep(f, 5) and f & 0xFFFFFFFF == 0x20222322; luts6[DAT] = f & 0xFFFFFFFF | (~f & 0xFFFFFFFF) << 32; conn(P["dx"][0], ("SLICE_X12Y48", "A6"))
for cell, v in luts6.items():
    s, b = cell.split("/"); t, st, _ = pinw[s]; o = int(C[cell]["params"]["INIT"])
    for i in range(64):
        if (o ^ v) >> i & 1: im.feature(t, "%s.%s.INIT[%02d]" % (N.fasm_site_prefix(st, s), b, i), value=v >> i & 1)
    print("%s %016x -> %016x" % (cell, o, v), file=sys.stderr)
# ---- route and time
arr = route_all()
for f in list(add):                        # a clock leaf needs that clock's row buffer on, in its tile or in the neighbour it is fed from (v8 did not: dead clock)
    q = re.match(r"(HCLK_R_X\d+Y\d+)\.HCLK_LEAF_CLK_B_\w+\.HCLK_CK_OUTIN_R([4-7])$", f)
    if q: x, y = db.xy[db.tidx[q[1]]]; t, = (n for n, i in db.tidx.items() if db.xy[i] == (x - 1, y)); feat(t, "ENABLE_BUFFER.HCLK_CK_BUFHCLK%d" % (int(q[2]) + 4))
    elif ".HCLK_LEAF_CLK" in f: q = re.match(r"(HCLK_[LR]\w*)\.HCLK_LEAF_CLK_B_\w+\.HCLK_CK_BUFHCLK(\d+)$", f); assert q, f; feat(q[1], "ENABLE_BUFFER.HCLK_CK_BUFHCLK" + q[2])
w = lambda b, k: arr[name(b), k][0]; T0 = .456; at_ = {}
ram_of = {b: v for b, v in bram_out.items()}
still = {b for n in ("wide", "fast", "hold", "wd") for b in m["netnames"][n]["bits"]}      # mode bits, and hold, which changes half a frame before it is used
def out_t(b):                              # worst arrival at the source of net b, from any clock edge
    if b in at_: return at_[b]
    if b in still: return -100.
    if b == NR: return T0 - 8          # settled one clock before it is used: its own path has 2 clocks, not 3
    if b in ffs: t = T0
    elif b in bram_out: t = 2.45           # RAM clock to output without output register
    elif b in ext: t = T0
    else: s, l = src[b]; A = [x for x in luts[b][0] if isinstance(x, int)]; t = .124 + max(out_t(x) + w(x, (s, l + str(j + 1))) for j, x in enumerate(A))
    at_[b] = t; return t
paths = []; multi = {b for n in ("eqv", "k0", "hold", "ia", "qa", "ib", "qb", "nr") for b in m["netnames"][n]["bits"]}   # from dsp_clk, or steady for 3 clocks when the enable comes (stream.v)
for a, (y, q, key) in enumerate(atoms):
    if not q or key[0] == dclk: continue
    s, l = where[a]; d, _, e = ffs[q]
    paths.append(((out_t(d) if y else out_t(d) + w(d, (s, L4[l] + "1")) + .124) + .1 + 8 * (q == NR), "D of n%d" % q, q in multi))
    if e is not None: paths.append((out_t(e) + w(e, (s, "CE")) + .25, "CE of n%d" % q, False))
for b, k in bram_in.items(): paths += [(out_t(b) + w(b, x) + .6, "%s.%s" % x, not x[1].startswith("EN")) for x in k]
paths.append((out_t(P["ev"][0]) + w(P["ev"][0], (EV[0], "A%d" % (EV[1] + 1))) + .124 + .1, "ev", False))
paths.sort(reverse=True); y = src[P["pin"][0]]; print("clock pin: Yaesu's flip-flop to the new LUT %.2f ns, half-clock pulse %.2f, LUT to the pad's tile %.2f; wire taken away: %s" % (*[w(b, (y[0], y[1] + str(1 + [x for x in luts[P["pin"][0]][0] if isinstance(x, int)].index(b)))) for b in [x for x in luts[P["pin"][0]][0] if isinstance(x, int)]], w(P["pin"][0], ("node", R18)), " ".join(gone)), file=sys.stderr)
for t, k, lim in (("one clock", False, 8), ("held for 3 clocks or more", True, 24)):
    l = [p for p in paths if p[2] == k]; print("125 MHz paths, %s (limit %d ns): %d fail; worst %s" % (t, lim, sum(p[0] > lim for p in l), ", ".join("%.2f %s" % p[:2] for p in l[:5])), file=sys.stderr)
open(sys.argv[1], "wb").write(im.seal()); open(sys.argv[1] + ".features", "w").write("\n".join(add) + "\n")
print("nets %d, PIPs added %d, frames touched %d" % (len(conns), F.tot, len(im.changed)), file=sys.stderr)
