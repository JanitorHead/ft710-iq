"""Frames of fpga/test_samples.sh, decoded as the PC will, against every sample the FPGA's own scope path produced."""
import collections, sys
for n in sys.argv[1:]:
    T = [l.split() for l in open("out/r11/%s.truth" % n)]; T = [(int(l[0]), int(l[1]) >> 8 & 0x3FFFFF, int(l[2]) >> 8 & 0x3FFFFF) for l in T if len(l) == 3]
    F = [l.split() for l in open("out/r11/%s.frames" % n)]; F = [(int(f[0]), bytes.fromhex(f[2])) for f in F if len(f) == 3 and len(f[2]) % 2 == 0 and f[1] != "FLASH"]
    sizes = collections.Counter(len(b) for _, b in F); kinds = collections.Counter(); hdr = []; runs = [[]]; bad = 0; empty = collections.Counter(); wide = None
    for _, b in F:
        if len(b) != 1700: continue
        half = b[850] >> 4 == 15 and b[852:854] == b"\xA5\xC3"; own = b[0] >> 4 == 15 and b[2:4] == b"\xA5\xC3"
        kinds["trace" if half else "ours" if own else "Yaesu" if b[850:] == b"\xCC" * 850 else "other"] += 1
        if not (half or own): continue
        p = int.from_bytes(b[850 if half else 0:], "big"); nb = 6800 if half else 13600
        for k in range(nb // 36):
            x = p >> (nb - 36 - 36 * k) & (1 << 36) - 1
            if x >> 32 == 15:
                bad += x >> 1 & 0x7FFFF != 0xA5C3E >> 1; wide = x & 1
                if x >> 23 & 1: hdr.append(x >> 24 & 255); bad += k != 0
                else:
                    empty["cont" if x >> 22 & 1 else "lost"] += 1
                    if not x >> 22 & 1: runs.append([])
            else:
                e, a, b_, c, d = x >> 32, x >> 24 & 255, x >> 16 & 255, x >> 8 & 255, x & 255
                runs[-1] += [(e, a << 8 | c, b_ << 8 | d)] if wide else [(e, a, b_), (e, c, d)]
        bad += p & (1 << nb % 36) - 1 != 0
    S = 6 if wide else 14; M = 65535 if wide else 255; same = lambda t, r: (t[1] << r[0] & 0x3FFFFF) >> S == r[1] and (t[2] << r[0] & 0x3FFFFF) >> S == r[2]
    print("%s: %d-bit samples | frame bytes %s | kinds %s | header steps %s | empty words %s | malformed %d | sample period %d clocks" % (n, 16 if wide else 8, dict(sizes), dict(kinds), dict(collections.Counter((b - a) & 255 for a, b in zip(hdr, hdr[1:]))), dict(empty), bad, sorted(b[0] - a[0] for a, b in zip(T, T[1:]))[len(T) // 2]))
    for r in runs:
        if len(r) < 100: continue
        mid = max(range(0, len(r) - 40, 40), key=lambda k: len({x[1:] for x in r[k:k + 40]})); full = lambda j: sum(same(T[j + i], r[i]) for i in range(max(0, -j), min(len(r), len(T) - j)))
        j = max((j for j in range(-mid, len(T) - mid - 40) if all(same(T[j + mid + i], r[mid + i]) for i in range(40))), key=full, default=0)      # a tone repeats: of the places where 40 samples fit, the best for the whole run
        pairs = [(T[j + i], r[i]) for i in range(len(r)) if 0 <= j + i < len(T)]; ok = sum(same(*x) for x in pairs)
        print("   run of %d samples at truth %d: %d of %d equal; exponents %d..%d" % (len(r), j, ok, len(pairs), min(x[0] for x in r), max(x[0] for x in r)))
