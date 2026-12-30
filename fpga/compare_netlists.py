"""Compare two recovered netlists: every original cell must keep type, parameters and the driver of every pin."""
import json, sys, collections
def load(p):
    n = json.load(open(p)); drv = {}
    for c in n["cells"]:
        for q, (net, d) in c["pins"].items():
            if d == "O": drv.setdefault(net, []).append(c["name"] + "." + q)
    return {c["name"]: c for c in n["cells"]}, drv
A, da = load(sys.argv[1]); B, db = load(sys.argv[2])
f = lambda net, d: net if net.startswith("1'b") else tuple(sorted(d.get(net, ["undriven"])))
miss = [c for c in A if c not in B]; new = [c for c in B if c not in A]; chg = []
for c in A:
    if c in B:
        a, b = A[c], B[c]
        if a["type"] != b["type"]: chg.append((c, "type", a["type"], b["type"]))
        for k in sorted(set(a["params"]) | set(b["params"])):
            if a["params"].get(k) != b["params"].get(k): chg.append((c, k, a["params"].get(k), b["params"].get(k)))
        for q in sorted(set(a["pins"]) | set(b["pins"])):
            x, y = (f(z["pins"][q][0], d) if q in z["pins"] else None for z, d in ((a, da), (b, db)))
            if x != y: chg.append((c, q, x, y))
print("original cells %d, missing %d, new %d, changed fields %d" % (len(A), len(miss), len(new), len(chg)))
for x in chg[:40]: print("  CHANGED", *[hex(v) if isinstance(v, int) else v for v in x])
print("  NEW", " ".join(new))
und = ["%s.%s" % (c, q) for c in new for q, (net, d) in B[c]["pins"].items() if d == "I" and not net.startswith("1'b") and net not in db]
print("  undriven inputs of new cells:", und or "none")
if len(sys.argv) > 3:
    for c in new:
        print(c, B[c]["type"], hex(B[c]["params"].get("INIT", 0)) if "INIT" in B[c]["params"] else "", {q: (f(v[0], db)[0] if not v[0].startswith("1'b") else v[0]) for q, v in sorted(B[c]["pins"].items()) if v[1] == "I"})
