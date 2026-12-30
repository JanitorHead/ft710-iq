"""How many units of Yaesu's scope trace make 1 dB. It WRITES the LEVEL of the scope (SS04) and restores it. The radio must be receiving. Ask its owner first.

It alternates the original LEVEL with others and fits a line to the noise and to the strongest signal. An independent check that touches nothing: the noise of an FFT
without averaging has a deviation of 5.57 dB, whatever the scale.   usage: measure_db.py [libft4222.so]"""
import os, select, signal, sys, time, glob; os.environ["QT_QPA_PLATFORM"] = "offscreen"; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../viewer")); import viewer as V, stream, reader, numpy as np
def bail(*_): raise SystemExit("signal")
for x in (signal.SIGTERM, signal.SIGHUP): signal.signal(x, bail)
cat = V.Cat(sorted(glob.glob(V.CAT_PORT))[0])
def ask(q):
    while select.select([cat.fd], [], [], .02)[0]: os.read(cat.fd, 999)
    cat.send(q); b = b""; e = time.monotonic() + .7
    while time.monotonic() < e and not b.endswith(b";"):
        if select.select([cat.fd], [], [], .05)[0]: b += os.read(cat.fd, 99)
    return b.decode(errors="replace")
KEYS = "FA; FD001; SS05; SS06; SS04; TX;".split(); old = {k: ask(k) for k in KEYS}; print("before ", old); base = old["SS04;"]
if old["TX;"] != "TX0;" or len(base) != 10 or base[:4] != "SS04": raise SystemExit("the radio is not in the state expected: nothing written")
dev = reader.Ft4222(reader.library()); units = stream.Units()
def grab(sec):
    end = time.monotonic() + sec; r = []; prev = None
    while time.monotonic() < end:
        for f in [d for kind, d in units.feed(dev.read(16384)) if kind == "block"]:
            t = V.Frame(f[2916:3067], f[:850])
            if t.tx: raise SystemExit("transmitting: stop")
            if (b := t.trace.tobytes()) != prev: r.append(t.trace.astype(float)); prev = b
    return np.array(r)
try:
    grab(1); a = grab(8); m = a.mean(0); peak = int(m[20:830].argmax()) + 20; quiet = np.argsort(m)[100:400]; quiet = quiet[(quiet > 20) & (quiet < 830)]
    print("noise %.1f, signal %.1f; deviation of the noise %.2f units; zeros %.2f %%" % (np.median(m), m[peak], np.median(a[:, quiet].std(0)), 100 * (a <= 0).mean()))
    b0 = float(base[4:-1]); rows = []
    for d in (10, -5, 15, 5, -10, 20):
        for x in (0, d):
            cat.send("SS04%+05.1f;" % (b0 + x)); time.sleep(.5); grab(.7); g = grab(3); got = ask("SS04;"); p = g.mean(0); rows.append((float(got[4:-1]) - b0, np.median(p), p[peak], 100 * (g <= 0).mean(), 100 * (g >= 254).mean()))
            print("LEVEL %s: noise %.1f, signal %.1f, at zero %.2f %%, at the top %.2f %%" % (got, *rows[-1][1:]))
    r = np.array(rows); up, ref = r[1::2], r[0::2]
    for name, c in (("noise", 1), ("signal", 2)):
        y = up[:, c] - (ref[:, c] + np.r_[ref[1:, c], ref[-1, c]]) / 2; s = (up[:, 0] * y).sum() / (up[:, 0] ** 2).sum(); print("%s: %.3f units per dB; residuals %s" % (name, s, np.round(y - s * up[:, 0], 1)))
finally:
    for _ in range(4):
        cat.send(base); time.sleep(.4)
        if ask("SS04;") == base: break
    dev.close(); new = {k: ask(k) for k in KEYS}; print("after  ", new); print("RESTORED" if new == old else "DIFFERENT")
