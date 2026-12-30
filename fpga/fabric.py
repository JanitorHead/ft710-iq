"""Routing fabric for additions to the SDR image: which wires are free, an A* router with negotiated congestion that only uses
free wires, delays, and helpers that set LUTs, flip-flops and features in the bitstream (graft.py)."""
import collections, heapq, json, os, re, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.join(H, "../upstream/tools")]
import xc7_netlist as N, xc7_db
from bitpatch import Image
B = os.path.join(H, "../upstream/build/"); DBP = os.environ["PRJXRAY_DB"]
fasm = open(B + "sdr/FT-710_SDR_V0104.fasm").read().splitlines(); feats = N.read_fasm(fasm); db = N.DB(DBP)
nl = json.load(open(B + "sdr/netlist.json")); C = {c["name"]: c for c in nl["cells"]}

# ---------------------------------------------------------------- routing graph
seg = {}
def bits_of(ty):
    if ty not in seg:
        p = os.path.join(DBP, "segbits_%s.db" % ty.lower()); s = xc7_db.load_segbits(p) if os.path.exists(p) else {}
        seg[ty] = {k.split(".", 1)[1]: v for k, v in s.items()}
    return seg[ty]
fwd = {}
def pips_from(ty):
    """{src wire: [dst wire]} of the PIPs that have configuration bits."""
    if ty not in fwd:
        d = collections.defaultdict(list)
        for dst, src in db.tile_type(ty)["pips"]:
            b = bits_of(ty).get(dst + "." + src)
            if b and (ty.startswith("BRAM") or any(not n for _, _, n in b)): d[src].append(dst)   # BRAM: direct = all bits 0
        fwd[ty] = d
    return fwd[ty]
node_of, members = {}, []
def node(ti, w):
    k = (ti, w); n = node_of.get(k)
    if n is not None: return n
    n = len(members); node_of[k] = n; mem = [k]; st = [k]
    while st:
        t, w = st.pop(); ty = db.ttype[t]; x, y = db.xy[t]; nb = []
        for dx, dy, oty, ow in db.conn.get((ty, w), ()):
            o = db.grid.get((x + dx, y + dy))
            if o is not None and db.ttype[o] == oty: nb.append((o, ow))
        nb += [(t, ow) for ow in db.always(ty).get(w, ())]
        for kk in nb:
            if kk not in node_of: node_of[kk] = n; mem.append(kk); st.append(kk)
    members.append(mem); return n
par = {}
def find(a):
    while par.setdefault(a, a) != a: par[a] = par[par[a]]; a = par[a]
    return a
used = set()
for t, f in feats.items():
    ti = db.tidx.get(t)
    if ti is None: continue
    pp = db.tile_type(db.ttype[ti])["pips"]
    for k in f:
        d = k.split(".")
        if len(d) == 2 and (d[0], d[1]) in pp:
            a, b = node(ti, d[0]), node(ti, d[1]); used |= {a, b}; par[find(a)] = find(b)
netnodes = collections.defaultdict(list)
for n in used: netnodes[find(n)].append(n)
print("original routing: %d nodes used in %d nets" % (len(used), len(netnodes)), file=sys.stderr)

pinw = {}                         # site -> {pin: (tile index, wire)}
for t in db.tiles:
    if db.tg[t]["type"].startswith(("CLB", "BRAM", "CLK_HROW")):
        for st, name, _ in db.sites_of(t):
            pinw[name] = (t, st, {p: (db.tidx[t], v["wire"] if isinstance(v, dict) else v) for p, v in st["site_pins"].items() if v})
vcc = set(); FIFO = {"RSTRAMARSTRAM": "RST", "RSTREGARSTREG": "RSTREG", "REGCLKARDRCLK": "RDRCLK", "CLKARDCLK": "RDCLK", "CLKBWRCLK": "WRCLK", "ENARDEN": "RDEN", "ENBWREN": "WREN", "DOBDO0": "DO16", "DOBDO1": "DO17", "DOBDO2": "DO18", "DOBDO3": "DO19", "DOBDO4": "DO20", "DOBDO5": "DO21", "DOBDO6": "DO22", "DOBDO7": "DO23", "DOPBDOP0": "DOP2"}   # lower RAMB18 half
def pin(site, p):
    if site == "node": return p
    d = pinw[site][2]; return node(*d[p if p in d else FIFO[p]])
AV = re.compile(r"^(LV|LVB|LH)"); PINW = re.compile(r"(IMUX|CTRL|CLK\d|BYP_L?\d|FAN_L?\d)"); _adj = {}
def adj(n):
    """[(node, pip)] reachable over one free PIP; input-pin wires are flagged so that only sinks use them."""
    r = _adj.get(n)
    if r is None:
        r = []
        for t, w in members[n]:
            for d in pips_from(db.ttype[t]).get(w, ()):
                if AV.match(d) or "CASC" in w + d: continue              # RAM address cascades need CASCOUT_*_ACTIVE in the other tile
                m = node(t, d)
                if m not in used and m not in vcc: r.append((m, (t, d, w), any(PINW.match(x) for _, x in members[m])))
        _adj[n] = r
    return r
pos = {}
def dist(n, tx, ty):
    if n not in pos: ms = members[n]; pos[n] = [db.xy[t] for t, _ in (ms if len(ms) < 40 else ms[::7])]
    return min(abs(x - tx) + abs(y - ty) for x, y in pos[n])
hist = collections.defaultdict(float); occ = collections.defaultdict(set)      # node -> nets using it (new nets only)
def route(name, srcs, sink, ok, pf):
    """A* from any node of the net to the sink. Busy nodes (other new nets) cost more each round."""
    tx, ty = db.xy[members[sink][0][0]]; best = {}; pq = []; back = {}
    for s in srcs: best[s] = 0; heapq.heappush(pq, (dist(s, tx, ty) * .22, 0, s))
    while pq:
        f, g, n = heapq.heappop(pq)
        if n == sink:
            path = []
            while n in back: q, pip = back[n]; path.append((n, pip)); n = q
            return path[::-1]
        if g > best[n]: continue
        for m, pip, ispin in adj(n):
            if m in srcs or ispin and m not in ok: continue
            o = len(occ[m] - {name}); ng = g + (1 + hist[m]) * (1 + pf * o)
            if ng < best.get(m, 1e9): best[m] = ng; back[m] = (n, pip); heapq.heappush(pq, (ng + dist(m, tx, ty) * .22, ng, m))
    raise SystemExit("no route for %s to %s" % (name, members[sink][:3]))

im = Image(B + "FT-710_SDR_V0104.bin"); add = []; conns = collections.OrderedDict()   # net -> (source, [sinks])
def feat(tile, f, **k): im.feature(tile, f, **k); add.append(tile + "." + f)
def lut(site, L, fn, nin):
    t, st, _ = pinw[site]; p = N.fasm_site_prefix(st, site)
    for i in range(64):
        if fn(*[(i >> b) & 1 for b in range(nin)]): im.feature(t, "%s.%sLUT.INIT[%02d]" % (p, L, i))
    add.append("%s.%s.%sLUT" % (t, p, L))
def ff(site, L, rst=0):
    t, st, _ = pinw[site]; p = N.fasm_site_prefix(st, site) + "."
    feat(t, p + L + "FFMUX.O6"); feat(t, p + L + "FF.ZINI")
    if not rst: feat(t, p + L + "FF.ZRST")
def net(name, src, *sinks): conns.setdefault(name, [src, []])[1].extend(sinks)
orig = lambda cell, p="Q": ("orig", C[cell]["pins"][p][0], cell, p)

def cut(cell):
    """Take away the original wire from a flip-flop to its only sink; returns the node at its end, to be driven by something new."""
    s, l = cell.split("/"); a = pin(s, l.replace("FF", "Q")); r = find(a); mine = set(netnodes[r]); last = set(mine); pips = []
    for t, f in feats.items():
        ti = db.tidx.get(t)
        if ti is None: continue
        pp = db.tile_type(db.ttype[ti])["pips"]
        for k in f:
            d = k.split(".")
            if len(d) == 2 and (d[0], d[1]) in pp and node(ti, d[1]) in mine: pips.append((t, k)); last.discard(node(ti, d[1]))
    assert len(last) == 1 and len(pips) == len(mine) - 1 and not _adj, (last, pips)
    for t, k in pips: im.feature(t, k, value=0); gone.append(t + "." + k)
    used.difference_update(mine - {a}); netnodes[r] = [a]; return last.pop()
gone = []
def origin(o):
    c = C[o[2]]; site = c["site"]; l = o[2].split("/")[-1]; pn = {"Q": l.replace("FF", "Q"), "O": "AMUX" if l == "F7AMUX" else l[0]}.get(o[3], o[3])
    if o[2].startswith("RAMB18"): n = pin(site, o[3])
    elif o[2].startswith("BUFHCE"): n = pin(site, "O")
    else: n = pin(site, pn)
    return netnodes[find(n)] if n in used else [n]
# ---------------------------------------------------------------- timing (prjxray delays, slowest corner, Elmore RC)
raw = {}
def rawtt(ty):
    if ty not in raw:
        j = json.load(open(os.path.join(DBP, "tile_type_%s.json" % ty))); raw[ty] = ({}, j["wires"])
        for v in j["pips"].values(): raw[ty][0][v["dst_wire"], v["src_wire"]] = v["src_to_dst"]
    return raw[ty]
def ncap(n):
    c = r = 0.
    for t, w in members[n]:
        v = rawtt(db.ttype[t])[1].get(w)
        if v: c += float(v.get("cap") or 0); r += float(v.get("res") or 0)
    return c, r
def delay(path):
    d = 0.
    for n, (ti, dst, src) in path:
        v = rawtt(db.ttype[ti])[0].get((dst, src)) or {}; c, r = ncap(n); x = v.get("delay") or ["0"] * 4
        d += max(map(float, x)) + (float(v.get("res") or 0) * (c + 30) + r * c / 2) * 1e-6      # ohm * fF = 1e-6 ns; 30 fF of load
    return d
def route_all():
    """Route every net of conns, set its PIPs and return {(net, sink): (delay ns, PIPs)}."""
    global tot, trees
    tot = 0; hops = {}; todo = {}
    for name, (src, sinks) in conns.items():
        ks = [pin(*x) for x in sinks]; bad = [x for x, k in zip(sinks, ks) if k in used]
        if bad: raise SystemExit("sink busy in the original: %s %s" % (name, bad))
        if src == "gnd":
            ps = {db.xy[t] for k in ks for t, _ in members[k][:1]}
            srcs = {node(ti, "GND_WIRE") for ti, (x, y) in enumerate(db.xy) if db.ttype[ti] in ("INT_L", "INT_R") and any(abs(x - a) < 4 and abs(y - b) < 7 for a, b in ps)}
        else: srcs = set(origin(src)) if src[0] == "orig" else {src[1]} if src[0] == "node" else {pin(*src)}
        ok = set(ks)                     # pin-type nodes this net may enter: its sinks and what feeds them inside the BRAM tile
        for k in ks:
            for t, w in members[k]:
                for dst, sw in db.tile_type(db.ttype[t])["pips"]:
                    if dst == w and db.ttype[t].startswith("BRAM"): ok.add(node(t, sw))
        todo[name] = (srcs, ks, ok)
    trees = {}; pf = .5
    for it in range(40):
        for name, (srcs, ks, ok) in todo.items():
            old = trees.get(name)
            if old and not any(len(occ[n]) > 1 for n, _ in old): continue
            for n, _ in old or (): occ[n].discard(name)
            seen = set(srcs); tree = []
            for k in sorted(ks, key=lambda k: min(dist(k, *db.xy[members[s][0][0]]) for s in list(srcs)[:50])):
                if k in seen: continue
                path = route(name, seen, k, ok, pf); hops[name, k] = len(path); tree += path; seen |= {n for n, _ in path}
            for n, _ in tree: occ[n].add(name)
            trees[name] = tree
        over = [n for n in occ if len(occ[n]) > 1]
        print("round %d: %d shared nodes" % (it, len(over)), file=sys.stderr)
        if not over: break
        for n in over: hist[n] += .6
        pf *= 1.5
    else: raise SystemExit("congested: " + str([(members[n][0], occ[n]) for n in over[:5]]))
    for tree in trees.values():
        for n, (ti, d, w) in tree: tot += 1; feat(db.tiles[ti], d + "." + w)
    arr = {}
    for name, (srcs, ks, ok) in todo.items():
        up1 = {n: (n, pip) for n, pip in trees[name]}; prev = {n: node(pip[0], pip[2]) for n, pip in trees[name]}
        for k, sk in zip(ks, conns[name][1]):
            q = []; n = k
            while n in up1: q.append(up1[n]); n = prev[n]
            arr[name, sk] = (delay(q[::-1]), len(q))
    return arr
