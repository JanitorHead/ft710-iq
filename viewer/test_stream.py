"""Synthetic band in the FPGA's format -> the viewer's unit cutter, samples and FFT: frequencies, continuity and CPU time at every span; then a damaged stream."""
import os, sys, time, types; os.environ["QT_QPA_PLATFORM"] = "offscreen"; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import numpy as np, stream
V = __import__("viewer")
for span in V.SPANS:
    sim = V.Sim(True); sim.mode = 0; sim.span = span; fs = V.IQ_RATE[span]; tone = span * .23; sim.sig = [(sim.freq + tone, 40, 0)]; sp = V.Spectrum(types.SimpleNamespace(hz=span / 1600, fine=0)); u = stream.Units(); rows = []; n = 0; fr = None; cpu = 0.; raw = []
    def feed(b):
        global n, fr, cpu
        raw.append(b); t = time.process_time()
        for k, x in u.feed(b + b"\xff" * (len(raw) % 5)):               # with filler bytes in between
            if k == "status": fr = V.Frame(x[4:155])
            else: rows.extend(sp.iq(x, fr)); n += 1
        cpu += time.process_time() - t
        if sim.t > 3: raise StopIteration
    sleep = time.sleep; time.sleep = lambda x: None
    try: sim.run(feed)
    except StopIteration: pass
    time.sleep = sleep; r = rows[-1]; f = r.f0 + r.df * int(r.v.argmax()) - sim.freq
    assert abs(f - tone) <= 1.5 * r.df and not sp.x.lost and not u.junk and sp.burst == (span > 200000) and sp.x.wide == (span <= 100000), (span, f, tone, sp.x.lost, u.junk, sp.burst)
    print("%7g kHz: %2d bits, %s, %5d frames, %4.1f rows/s of %5d points, %.1f Hz per point; CPU %.0f %%" % (span / 1e3, 16 if sp.x.wide else 8, "bursts    " if sp.burst else "continuous", n, len(rows) / 3, len(r.v), r.df, 100 * cpu / 3))
b = bytearray(b"".join(raw)); k = 60000; del b[k:k + 777]; b[200000:200100] = os.urandom(100); u = stream.Units(); x = stream.Samples(); n = 0
for i in range(0, len(b), 5000):
    for kind, y in u.feed(bytes(b[i:i + 5000])): n += kind == "fpga"; kind == "fpga" and x.feed(y)
assert 1 <= x.lost + x.bad <= 4, (x.lost, x.bad); print("damaged stream: %d bytes not recognised, %d frames lost of %d, and it goes on" % (u.junk, x.lost, n + x.lost))
s = bytes(b); one = int.from_bytes(s[300000:], "big"); m = len(s) - 300000; s = s[:300000] + ((one >> 1) | 1 << 8 * m - 1).to_bytes(m, "big"); m = 700000; tail = int.from_bytes(s[m:], "big"); s = s[:m] + (tail << 3 & (1 << 8 * (len(s) - m)) - 1).to_bytes(len(s) - m, "big")     # one bit too many and, later, three too few
u = stream.Units(); x = stream.Samples(); n = 0; t = time.process_time()
for i in range(0, len(s), 16384):
    for kind, y in u.feed(s[i:i + 16384]): n += kind == "fpga"; kind == "fpga" and x.feed(y)
assert u.slips == 2 and x.lost + x.bad <= 8, (u.slips, x.lost, x.bad); print("with two bit slips: %d corrected, %d frames lost of %d, CPU %.0f %%" % (u.slips, x.lost, n + x.lost, 100 * (time.process_time() - t) / 3))
raw = [i for i in range(256)]; g = V.Sim(True); fs = 156250.; z = .2 * np.exp(2j * np.pi * .013 * np.arange(752 * 256)) + .001 * np.random.default_rng(2).normal(size=752 * 256); fr = [g.frame(z[752 * k:752 * k + 700], False) for k in range(256)]; rng = np.random.default_rng(3); ok = 0
for f in fr: k = int(rng.integers(5, 1690)); ok += stream.repair(f[:k] + b"\xff" + f[k:]) == f
two = 0
for f in fr: k, q = sorted(rng.integers(5, 1690, 2)); two += stream.repair(f[:k] + b"\xff" + f[k:q] + b"\xff" + f[q:]) == f
assert two >= 230, two; print("with two: %d of 256" % two)
assert all(stream.repair(f + bytes(j)) == f for f in fr[:64] for j in (1, 2, 3)), "bytes after a whole frame"
assert ok >= 250, ok; print("filler byte inside a frame: %d of 256 repaired exactly" % ok)
near = 0
for f in fr:
    k = int(rng.integers(5, 1690)); g = stream.repair(f[:k] + bytes([int(rng.integers(0, 256))]) + f[k:]); near += sum(a != b for a, b in zip(f, g)) < 30
assert near >= 215, near; print("any other byte inside: %d of 256 repaired but for 30 bytes" % near)
g = V.Sim(True); st = bytearray(1184); st[160:164] = b"IQ30"; st[-16:] = stream.TAIL; z = .2 * np.exp(2j * np.pi * .013 * np.arange(188 * 512)); whole = np.frombuffer(b"".join(g.frame(z[188 * k:188 * k + 188], True) for k in range(512)) * 2, np.uint8)
def split(k): c = whole[1700 * k + 1234:1700 * k + 2935].astype(int); return ((c[:-1] << k % 7 + 1 | c[1:] >> 7 - k % 7) & 255).astype(np.uint8).tobytes()      # DISPLAY out of step: each piece starts in the middle of a frame and some bits off
u = stream.Units(); wire = b"".join(b"".join(split(4 * i + j) for j in range(4)) + bytes(st) for i in range(106)); good = b"".join(whole[6800 * i:6800 * i + 6800].tobytes() + bytes(st) for i in range(20)); t = time.process_time(); k = 0
for i in range(0, len(wire), 16384): k += sum(a == "block" for a, _ in u.feed(wire[i:i + 16384]))
t = time.process_time() - t; back = sum(a == "fpga" for a, _ in u.feed(good + bytes(5000))); assert not k and t < .3 and back >= 72, (k, t, back); print("1 s of split frames: no false trace, CPU %.0f %%; afterwards, %d of 80 good frames" % (100 * t, back))
