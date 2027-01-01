"""The radio's own screen, put together from the packets of display/screen.c: 800 x 480. Only what changes comes.
usage: screen.py PICTURE.png [libft4222.so]     takes one picture and ends. The viewer must be closed: only one program can read the radio."""
import collections, struct, time
import numpy as np
W, H, LAYERS = 800, 480, 3               # layers: background; scope, meter and frequency; menus and popups
LEN = np.array([v + 1 if v < 48 else 50 * (v - 47) for v in range(64)]); SHIFT = np.tile(np.arange(0, 8, 2), W); USE = np.concatenate([0 * LEN, 0 * LEN + 1, LEN, 0 * LEN])         # dots of each token, and colours

def numbers(d):
    """The number of the contents of each row, as row() in display/screen.c makes it."""
    w = np.ascontiguousarray(d).view("<u4").reshape(len(d) * 10, 5, 8); P = np.uint32(0x9E3779B1); ror = lambda x, n: x >> np.uint32(n) | x << np.uint32(32 - n); a = np.ones(len(w), np.uint32); b = a * np.uint32(2)
    for k in range(5):
        for j in range(0, 8, 2): a = a * P + w[:, k, j]; b = b * P + w[:, k, j + 1]
        a = a ^ ror(b, 15); b = b + ror(a, 17)
    a = ((a ^ a >> np.uint32(15)) * np.uint32(0x85EBCA77) + b).reshape(-1, 10); h = np.ones(len(d), np.uint32)
    for k in range(10): h = ((h ^ h >> np.uint32(15)) * P) ^ a[:, k]
    return ((h ^ h >> np.uint32(16)) | np.uint32(1)).tolist()

class Screen:
    def __init__(self, clock=time.monotonic):
        self.clock = clock; self.dots = np.zeros((LAYERS, H, W), "<u2"); self.got = np.zeros((LAYERS, H), bool); self.windows = (None, None); self.im = np.zeros((H, W), "<u2"); self.new = False
        self.seen = [[None] * H for _ in range(LAYERS)]; self.old = [[None] * H for _ in range(LAYERS)]           # of each row, its contents and those before: [number, dots], as the radio remembers them
        self.last = self.bad = None; self.again = [int(time.time() * 10) & 7, 0, 0]; self.t = -1.; self.since = clock(); self.count = self.lost = 0; self.looked = collections.deque(maxlen=64)
    def feed(self, kind, b):
        """A "screen" or "torn" unit of stream.py."""
        size, number, _ = struct.unpack_from("<HBB", b, 4)
        if self.last is not None and 0 < (gone := number - self.last - 1 & 255) < 9: self.lost += gone; self.miss(self.last + 1)          # they did not even look like packets
        self.last = number
        if kind == "torn": self.lost += 1; self.miss(number); return
        self.looked.append(struct.unpack_from("<HH", b, 12)); win = tuple(self.window(b[16 + 20 * k:36 + 20 * k]) for k in (0, 1)); self.count += 1; p = 56; new = []; T = []; C = []; K = []; O = {}; done = {}; sums = []
        while p < size:
            head, = struct.unpack_from("<I", b, p); p += 4; l = head & 3; y = head >> 2 & 511
            if l < 3:
                c = head >> 11 & 1023; n = head >> 21; C.append(np.frombuffer(b, "<u2", c, p)); p += 2 * c + 3 & ~3; t = np.frombuffer(b, np.uint8, n, p); T.append(t); m = int(USE[t].sum()); K.append(np.frombuffer(b, np.uint8, m + 3 >> 2, p + n).repeat(4)[:m]); p += n + (m + 3 >> 2) + 3 & ~3; e = [None, None]
                if (t > 191).any():                                                 # some of it is as it was
                    if self.seen[l][y] is None: self.miss(number); O[len(new)] = self.dots[l, y].copy()
                    else: O[len(new)] = self.seen[l][y][1]
                new.append(e); self.old[l][y] = self.seen[l][y]; self.seen[l][y] = e; done[l, y] = e
            else:
                l = head >> 11 & 3; far = head >> 14 & 63; s = (self.old if head >> 13 & 1 else self.seen)[l]; rows = []; sums.append((struct.unpack_from("<I", b, p)[0], rows)); p += 4
                for y in range(y, y + (head >> 20) + 1):
                    e = s[y - far]; rows.append(e)
                    if e: self.old[l][y] = self.seen[l][y]; self.seen[l][y] = e; done[l, y] = e
        if T:
            d = self.decode(T, self.colours(K, C), O)
            if d is None: self.miss(number); d = np.zeros((len(T), W), "<u2")
            for e, h, r in zip(new, numbers(d), d): e[:] = h, r.copy()
        if any(None in rows or sum(e[0] for e in rows) & 0xFFFFFFFF != h for h, rows in sums): self.miss(number)
        for (l, y), e in done.items():
            self.dots[l, y] = e[1]
            if not self.got[l, y]: self.got[l, y] = True; self.since = self.clock()
        if win != self.windows: self.windows = win; self.merge(np.arange(H))
        elif done: self.merge(np.unique([y for _, y in done]))
    @staticmethod
    def colours(K, C):
        """All the colours of a packet, one after another, from which of the last three each one is and the new ones. None: there are not as many new ones."""
        which = np.concatenate([k >> SHIFT[:len(k)] & 3 for k in K]); fresh = np.concatenate(C).tolist()
        if (which == 3).sum() != len(fresh): return None
        fresh.reverse(); a = b = c = 0; out = []
        for k in which.tolist():
            if k == 1: a, b = b, a
            elif k == 2: a, b, c = c, a, b
            elif k: a, b, c = fresh.pop(), a, b
            out.append(a)
        return np.array(out, "<u2")
    @staticmethod
    def decode(T, C, O={}):
        """The rows of a packet: all their tokens at once. Each dot says where its colour is, or that it is as in the row before. O: what was in some of them."""
        if C is None: return None
        t = np.concatenate(T); c = np.concatenate([np.zeros(1, "<u2"), C]); m = len(c); n = LEN[t & 63]; kind = t >> 6
        if n.sum() != W * len(T) or (np.add.reduceat(n, np.cumsum([0, *map(len, T)])[:-1]) != W).any() or np.where(kind == 2, n, kind == 1).sum() != m - 1: return None
        end = np.cumsum(np.where(kind == 2, n, kind == 1)); k = np.repeat(kind, n); at = np.repeat(end, n); lit = k == 2; z = np.repeat(np.cumsum(n), n); at[lit] -= (z - np.arange(len(z)) - 1)[lit]; at[k == 0] = 0
        at = at.reshape(-1, W)
        if O: c = np.concatenate([c, *O.values()]); x = np.array([*O]); k = k.reshape(-1, W)[x]; at[x] = np.where(k == 3, m + np.arange(k.size).reshape(k.shape), at[x])
        r = np.maximum.accumulate(np.where(at > 0, np.arange(len(T))[:, None], 0), 0); return c[at[r, np.arange(W)]]
    def miss(self, number):
        """Something is missing from this packet on."""
        if self.bad is None: self.bad = number & 255
    @staticmethod
    def window(b):
        """(top, height, left, width) of a layer's opaque window, or None."""
        on, y, h, x, w, alpha = struct.unpack_from("<B3x4H3xB", b); return (y, h, x, w) if on == 1 and alpha else None
    def look(self):
        """What remote.message() has to say now."""
        now = self.clock()
        if not self.whole and now - self.since > 1: self.since = now; self.again[0] = self.again[0] + 1 & 7                # something is missing and nothing new comes: everything again
        if self.bad is not None and now - self.t > .06: self.t = now; self.again[1] = self.again[1] + 1 & 3; self.again[2] = self.bad; self.bad = None
        return 1 | self.again[0] << 1 | self.again[1] << 4 | self.again[2] << 6
    def merge(self, rows):
        """As the radio does for its own screen shots: black is transparent, except inside a layer's window."""
        m = self.dots[0, rows]
        for l, w in zip((1, 2), self.windows):
            d = self.dots[l, rows]; k = d != 0
            if w: y, h, x, n = w; k[(rows >= y) & (rows < y + h), x:x + n] = True
            np.copyto(m, d, where=k)
        self.im[rows] = m; self.new = True
    def speed(self):
        """Rows per second that the radio looks at."""
        (r, t), (s, u) = self.looked[0], self.looked[-1]; return (s - r & 65535) / max(1, u - t & 65535) * 100
    @property
    def whole(self): return bool(self.got.all())

def picture(im):
    """QImage of it."""
    from PySide6.QtGui import QImage
    return QImage(im.tobytes(), W, H, 2 * W, QImage.Format_RGB16).copy()

if __name__ == "__main__":
    import os, sys
    out = sys.argv.pop(1) if len(sys.argv) > 1 else sys.exit(__doc__); os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); import reader, remote, stream
    d = reader.Ft4222(reader.library()); u = stream.Units(); s = Screen(); end = time.monotonic() + 10
    try:
        while not s.whole and time.monotonic() < end:
            for k, b in u.feed(d.read(16384, remote.message(look=s.look()))): k in ("screen", "torn") and s.feed(k, b)
    finally: d.close()
    if not s.whole: sys.exit("not the whole screen: %d of %d pieces. Is the radio on, with display/screen.c in its firmware?" % (s.got.sum(), s.got.size))
    picture(s.im).save(out) or sys.exit("cannot write " + out)
