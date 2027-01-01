"""The radio's screen by USB: packets as display/screen.c makes them, through a link that loses and spoils bytes, up to the picture. No radio needed."""
import os, struct, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, panel, remote, screen, stream
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
rng = np.random.default_rng(1); BLOCK = bytes(850) + bytes(840) + rng.bytes(1414) + b"RC02" + bytes(972) + stream.TAIL; assert len(BLOCK) == 4096
words = lambda b: b + bytes(-len(b) % 4)
def rows(l, g, d):
    d = d.ravel(); at = np.flatnonzero(np.r_[True, d[1:] != d[:-1]]); runs = [(min(255, n - k), d[a]) for a, n in zip(at, np.diff(np.r_[at, len(d)])) for k in range(0, n, 255)]; n = len(runs)
    if n > 4200: return struct.pack("<BBH", l, g, 0) + d.tobytes()
    return struct.pack("<BBH", l, g, n) + words(bytes(r[0] for r in runs)) + words(np.array([r[1] for r in runs], "<u2").tobytes())
def window(w): return struct.pack("<B3x4H3xB4x", 1, *w, 255) if w else bytes(20)
def packet(number, parts, windows=(None, None)):
    body = b"".join(map(window, windows)) + b"".join(parts); a = b = 0
    for w in struct.unpack("<%dI" % (len(body) // 4), body): a = a + w & 0xFFFFFFFF; b = b + a & 0xFFFFFFFF
    return struct.pack("<4sHBxI", b"SCRN", len(body) + 12, number & 255, a ^ b) + body
now = [0.]; dots = np.zeros((3, 480, 800), "<u2"); dots[0, 100:300, 50:700] = 0x1234; dots[1, 200:260] = rng.integers(0, 65536, (60, 800)); dots[1, 10:60, 400:790] = 0xFFFF; dots[2, 300:340, 100:300] = 0x07E0; dots[2, 310:320, 110:200] = 0
def merged(windows):
    m = dots[0].copy()
    for l, w in zip((1, 2), windows):
        k = dots[l] != 0
        if w: k[w[0]:w[0] + w[1], w[2]:w[2] + w[3]] = True
        m[k] = dots[l][k]
    return m
def link(units, seed=0):
    """FF bytes between units, as in the radio."""
    r = np.random.default_rng(seed); return b"".join(b"\xff" * int(r.integers(0, 5)) + u for u in units) + BLOCK * 6
def run(s, data, step=16384):
    u = stream.Units(); kinds = []
    for i in range(0, len(data), step):
        for k, b in u.feed(data[i:i + step]): kinds.append(k); k in ("screen", "torn") and s.feed(k, b)
    return kinds
W2 = ((0, 0, 0, 0), (300, 40, 100, 200)); all_rows = [(l, g) for l in range(3) for g in range(60)]
def packets(windows=(None, None)): return [packet(i, [rows(l, g, dots[l, 8 * g:8 * g + 8]) for l, g in all_rows[i:i + 1]], windows) for i in range(180)]
s = screen.Screen(lambda: now[0]); k = run(s, link([x for p in packets() for x in (p, BLOCK)])); assert k.count("screen") == 180 and "torn" not in k and s.whole and np.array_equal(s.im, merged((None, None))) and not s.torn
s.feed("screen", packet(180, [], (None, W2[1]))); assert np.array_equal(s.im, merged((None, W2[1]))) and s.im[312, 150] == 0 != s.im[290, 150], "black inside a menu's window is black"
# spoiled: an FF inside, a byte changed, and one packet that is not there at all
s = screen.Screen(lambda: now[0]); p = packets(); bad = list(p); bad[10] = p[10][:70] + b"\xff" + p[10][70:]; bad[90] = p[90][:900] + bytes([p[90][900] ^ 1]) + p[90][901:]; bad[120] = b""; k = run(s, link(bad, 1), 5000)
assert k.count("torn") == 2 and s.got.sum() == 177 and sorted(s.torn) == [10, 90, 120], (k.count("torn"), s.got.sum(), s.torn)
asked = []
for _ in range(40): now[0] += .02; l = s.look(); asked.append((l >> 4 & 3, l >> 6 & 255)); assert l & 1 and l < 1 << 18
new = [b for a, b in zip([(0, 0)] + asked, asked) if a != b]; assert sorted(x[1] for x in new) == [10, 90, 120] and len({x[0] for x in new}) == 3, "each one asked for once"
run(s, link([packet(180 + i, [rows(*all_rows[n], dots[all_rows[n][0], 8 * all_rows[n][1]:][:8])]) for i, n in enumerate((10, 90, 120))])); assert s.whole and np.array_equal(s.im, merged((None, None)))
# nothing comes: everything is asked for again after a while
s = screen.Screen(lambda: now[0]); a = s.look() >> 1 & 7; now[0] += 5; assert (s.look() >> 1 & 7) == (a + 1) % 8
# the message to the radio, next to a finger and a key
for l in (1, 0x2A5A5, 0x3FFFF):
    a, b = struct.unpack_from("<2I", remote.message(799, 479, 1, 0x312, 3, -5, 9, l), 4); assert (a >> 10 & 63) | (a >> 25 & 63) << 6 | (b >> 10 & 63) << 12 == l and (a & 0x3FF, a >> 16 & 0x1FF, a >> 31, b & 0x3FF, b >> 16 & 255, b >> 24) == (799, 479, 1, 0x312, 3, 251)
# the window: it asks only a radio that can, shows the picture, and stops when hidden
app = QApplication([]); got = []; w = panel.Panel(panel.Hand(got.append)); w.resize(840, 700); w.show(); looks = lambda: [struct.unpack_from("<I", m, 4)[0] >> 10 & 1 for m in got]
w.able(1); QTest.qWait(60); assert not any(looks()) and w.note.isVisible(); w.able(2); QTest.qWait(60); assert looks()[-1] == 1 and not w.note.isVisible()
for x in packets(): w.packet("screen", x)
w.refresh(); c = w.screen.im.pixelColor(500, 30); assert (c.red(), c.green(), c.blue()) == (255, 255, 255); w.hide(); QTest.qWait(60); assert looks()[-1] == 0
print("screen correct")
