"""The radio's screen by USB: packets as display/screen.c makes them, through a link that loses and spoils bytes, up to the picture. No radio needed."""
import os, struct, sys, zlib
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, panel, remote, screen, stream
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
rng = np.random.default_rng(1); BLOCK = bytes(850) + bytes(840) + rng.bytes(1414) + b"RC04" + bytes(972) + stream.TAIL; assert len(BLOCK) == 4096
words = lambda b: b + bytes(-len(b) % 4)
def tokens(kind, n):
    out = []
    while n: k = 50 * (n // 50) or min(n, 48); out.append(kind << 6 | (k // 50 + 47 if n >= 50 else k - 1)); n -= k
    return out
def coded(l, y, C, T):
    """A row: its colours, each one of the last three, known or not from before this row, or a new one."""
    last = [None] * 3; new = []; which = []
    for v in map(int, C):
        if v in last: which.append(last.index(v)); last.remove(v)
        else: which.append(3); new.append(v); last.pop()
        last.insert(0, v)
    which += [0] * (-len(which) % 4); w = bytes(a | b << 2 | c << 4 | d << 6 for a, b, c, d in zip(*[iter(which)] * 4)); return struct.pack("<I", l | y << 2 | len(new) << 11 | len(T) << 21) + words(np.array(new, "<u2").tobytes()) + words(bytes(T) + w)
class Coder:
    """What display/screen.c does with the rows of one packet, less cleverly."""
    def __init__(self): self.above = np.zeros(800, "<u2")
    def row(self, l, y, d):
        T = []; C = []; i = 0; same = d == self.above
        while i < 800:
            j = i + 1
            while j < 800 and same[j] == same[i]: j += 1
            if same[i]: T += tokens(0, j - i); i = j; continue
            k = i + 1
            while k < j and d[k] == d[i]: k += 1
            if k - i > 2: T += tokens(1, k - i); C += [d[i]] * len(tokens(1, k - i)); i = k; continue
            T += tokens(2, j - i); C += list(d[i:j]); i = j
        self.above = d.copy(); return coded(l, y, C, T)
def number(d):
    """Of the contents of a row, as the C of display/screen.c does it, one step at a time."""
    M = 0xFFFFFFFF; ror = lambda x, n: (x >> n | x << 32 - n) & M; w = [int(x) for x in d.copy().view("<u4")]; h = 1
    for k in range(0, 400, 40):
        a, b = 1, 2
        for j in range(k, k + 40, 8):
            for i in range(j, j + 8, 2): a = (a * 0x9E3779B1 + w[i]) & M; b = (b * 0x9E3779B1 + w[i + 1]) & M
            a ^= ror(b, 15); b = (b + ror(a, 17)) & M
        h = (h ^ h >> 15) * 0x9E3779B1 & M ^ ((a ^ a >> 15) * 0x85EBCA77 + b) & M
    return (h ^ h >> 16) | 1
def block(l, y, n, which, far, rows): return struct.pack("<2I", 3 | y << 2 | l << 11 | which << 13 | far << 14 | n - 1 << 20, sum(map(number, rows)) & 0xFFFFFFFF)
def rows(l, g, d): c = Coder(); return b"".join(c.row(l, 8 * g + k, r) for k, r in enumerate(d))
def window(w): return struct.pack("<B3x4H3xB4x", 1, *w, 255) if w else bytes(20)
def packet(number, parts, windows=(None, None)):
    body = bytes(4) + b"".join(map(window, windows)) + b"".join(parts); a = b = 0
    for w in struct.unpack("<%dI" % (len(body) // 4), body): a = a + w & 0xFFFFFFFF; b = b + a & 0xFFFFFFFF
    return struct.pack("<4sHBxI", b"SCR2", len(body) + 12, number & 255, a ^ b) + body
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
s = screen.Screen(lambda: now[0]); k = run(s, link([x for p in packets() for x in (p, BLOCK)])); assert k.count("screen") == 180 and "torn" not in k and s.whole and np.array_equal(s.im, merged((None, None))) and s.bad is None
s.feed("screen", packet(180, [], (None, W2[1]))); assert np.array_equal(s.im, merged((None, W2[1]))) and s.im[312, 150] == 0 != s.im[290, 150], "black inside a menu's window is black"
assert screen.numbers(dots[1, 200:203]) == [number(r) for r in dots[1, 200:203]]
# a waterfall: one new row and the others one further down, twice in one packet; a row that goes back to what it was; one copied from the row above as it is now
no = 181
for step in range(3):
    parts = []
    for _ in range(1 + step % 2): dots[1, 201:260] = dots[1, 200:259].copy(); dots[1, 200] = rng.integers(0, 65536, 800); parts += [Coder().row(1, 200, dots[1, 200]), block(1, 201, 59, 1, 1, dots[1, 201:260])]
    s.feed("screen", packet(no, parts)); no += 1; assert s.bad is None and np.array_equal(s.im, merged((None, None))), step
was = dots[0, 5].copy(); s.feed("screen", packet(no, [Coder().row(0, 5, dots[0, 120]), block(0, 5, 1, 1, 0, [was])])); assert s.bad is None and np.array_equal(s.im, merged((None, None)))
dots[1, 301] = dots[1, 300]; s.feed("screen", packet(no + 1, [block(1, 301, 1, 0, 1, [dots[1, 300]])])); assert s.bad is None and np.array_equal(s.im, merged((None, None)))
# only some tiles of a row change: the others are as they were; the row after it is coded from the whole of it
new = dots[0, 120:122].copy(); new[:, 80:160] = 0x5555; c = Coder(); c.above = new[0]; T = bytes(tokens(3, 80) + tokens(1, 80) + tokens(3, 640)); colours = tokens(1, 80)
first = coded(0, 120, [0x5555] * len(colours), T)
s.feed("screen", packet(no + 2, [first, c.row(0, 121, new[1])])); dots[0, 120:122] = new; assert s.bad is None and np.array_equal(s.im, merged((None, None))) and s.seen[0][120][0] == number(new[0])
# what it does not have, or is not what the radio says: asked for
for part in (first, block(1, 200, 1, 0, 0, [dots[1, 200]])): e = screen.Screen(); e.feed("screen", packet(7, [part])); assert e.bad == 7
s.feed("screen", packet(no + 3, [block(1, 100, 1, 0, 1, [dots[1, 205]])])); assert s.bad == no + 3 & 255
# spoiled: a byte too many in three packets, which is mended; a byte changed, and one packet that is not there at all
s = screen.Screen(lambda: now[0]); p = packets(); bad = list(p); bad[10] = p[10][:70] + b"\xff" + p[10][70:]; bad[90] = p[90][:200] + bytes([p[90][200] ^ 1]) + p[90][201:]; bad[120] = b""; bad[100] = p[100][:333] + b"\x42" + p[100][333:]; bad[101] = p[101][:-1] + b"\0" + p[101][-1:]; k = run(s, link(bad, 1), 5000)
assert k.count("torn") == 1 and s.got.sum() == 178 * 8 and s.lost == 2 and s.bad == 90, (k.count("torn"), s.got.sum(), s.lost, s.bad)
asked = []
for _ in range(40): now[0] += .02; l = s.look(); asked.append((l >> 4 & 3, l >> 6 & 255)); assert l & 1 and l < 1 << 18
assert {b for a, b in asked} == {90} and len({a for a, b in asked}) == 1, "asked for once, from the first one on"
run(s, link([packet(180 + i, [rows(*all_rows[n], dots[all_rows[n][0], 8 * all_rows[n][1]:][:8])]) for i, n in enumerate((90, 120))])); assert s.whole and np.array_equal(s.im, merged((None, None)))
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
