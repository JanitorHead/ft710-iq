"""Check of out/tb_stream.txt against out/tb_truth.txt (fpga/tb_stream.v): whole frames, traces, gaps, and every sample."""
import collections, sys
s22 = lambda x: int(x, 16) - (int(x, 16) >> 21 << 22); T = [tuple(map(s22, l.split())) for l in open("out/tb_truth.txt") if "x" not in l]
L = [l.split() for l in open("out/tb_stream.txt")]; F = [l for l in L if l[0] == "F"][2:-2]; C = 0xA5C3F; trace = bytes((k * 7 + 3) & 255 for k in range(850)); sz = collections.Counter(int(f[1]) for f in F)
s16 = lambda v: v - (v >> 15 << 16); wide = 0; s8 = lambda v: v - (v >> 7 << 8); out = []; run = []; hdr = []; marks = collections.Counter(); kinds = collections.Counter(); gaps = collections.defaultdict(list); bad = 0
for f in F:
    b = bytes.fromhex(f[4]); half = b[:850] == trace; own = (b[2] << 8 | b[3]) == C >> 4
    if half and b[850:] == b"\xCC" * 850: kinds["Yaesu"] += 1; continue
    kinds["trace" if half else "ours" if own else "?"] += 1; gaps["before a trace" if half else "before ours"].append(float(f[3])); p = int.from_bytes(b[850 if half else 0:], "big"); nb = 6800 if half else 13600
    for k in range(nb // 36):
        x = p >> (nb - 36 - 36 * k) & (1 << 36) - 1
        if x >> 32 == 15:
            if (x | 1) & 0xFFFFF != C: bad += 1
            wide = x & 1
            if x >> 23 & 1: hdr.append(x >> 24 & 255); bad += k != 0
            else:
                marks["cont" if x >> 22 & 1 else "lost"] += 1
                if not x >> 22 & 1: out.append(run); run = []
        elif wide: run.append((x >> 32, s16(x >> 16 & 0xFF00 | x >> 8 & 255), s16(x >> 8 & 0xFF00 | x & 255)))
        else: run += [(x >> 32, s8(x >> 24 & 255), s8(x >> 16 & 255)), (x >> 32, s8(x >> 8 & 255), s8(x & 255))]
    bad += p & (1 << nb % 36) - 1 != 0
out.append(run); print("frame bits", dict(sz), "| kinds", dict(kinds), "| header counter steps", dict(collections.Counter((b - a) & 255 for a, b in zip(hdr, hdr[1:]))), "| empty words", dict(marks), "| malformed", bad, "| bits", 16 if wide else 8)
print("gap us:", {k: (round(min(v), 1), round(max(v), 1)) for k, v in gaps.items()}, "| FFT starts at c", sorted({l[1] for l in L if l[0] == "EV"}), "x", sum(l[0] == "EV" for l in L), "| bank changes", sum(l[0] == "BANK" for l in L))
top = {}
for j, (i, q) in enumerate(T): top.setdefault((i >> 14, q >> 14), []).append(j)
S = 6 if wide else 14; M = 65535 if wide else 255
same = lambda k, e, i, q: (T[k][0] << e & 0x3FFFFF) >> S == i & M and (T[k][1] << e & 0x3FFFFF) >> S == q & M
def fit(run):
    ok = lambda j: all(same(j + n, e, i, q) for n, (e, i, q) in enumerate(run[:40]))
    j = next((j for j in range(len(T) - len(run) + 1) if ok(j)), None)
    return j, None if j is None else sum(not same(j + n, e, i, q) for n, (e, i, q) in enumerate(run))
for r in [r for r in out if len(r) > 40][:6]: j, w = fit(r); print("run of %d samples: starts at truth %s, wrong %s; exponents %d..%d" % (len(r), j, w, min(x[0] for x in r), max(x[0] for x in r)))
