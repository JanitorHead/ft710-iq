"""The radio's own screen, put together from the packets of display/screen.c: 800 x 480. Only what changes comes.
usage: screen.py PICTURE.png [libft4222.so]     takes one picture and ends. The viewer must be closed: only one program can read the radio."""
import collections, struct, time
import numpy as np
W, H, GROUPS, LAYERS = 800, 480, 60, 3          # groups of 8 rows; layers: background; scope, meter and frequency; menus and popups

class Screen:
    def __init__(self, clock=time.monotonic):
        self.clock = clock; self.dots = np.zeros((LAYERS, H, W), "<u2"); self.got = np.zeros((LAYERS, GROUPS), bool); self.windows = (None, None); self.im = np.zeros((H, W), "<u2"); self.new = False
        self.last = None; self.torn = collections.deque(maxlen=8); self.again = [int(time.time() * 10) & 7, 0, 0]; self.t = -1.; self.since = clock(); self.count = self.lost = 0
    def feed(self, kind, b):
        """A "screen" or "torn" unit of stream.py."""
        size, number, _ = struct.unpack_from("<HBB", b, 4)
        if self.last is not None:
            for k in range(1, (number - self.last) & 255):
                if k < 9: self.torn.append(self.last + k & 255); self.lost += 1          # they did not even look like packets
        self.last = number
        if kind == "torn": self.torn.append(number); self.lost += 1; return
        win = tuple(self.window(b[12 + 20 * k:32 + 20 * k]) for k in (0, 1)); p = 52; done = set(); self.count += 1
        while p < size:
            l, g, n = struct.unpack_from("<BBH", b, p); p += 4; r = slice(8 * g, 8 * g + 8)
            if l >= LAYERS or g >= GROUPS: break
            if n: d = np.repeat(np.frombuffer(b, "<u2", n, p + (n + 3 & ~3)), np.frombuffer(b, np.uint8, n, p)); p += (n + 3 & ~3) + (2 * n + 3 & ~3)
            else: d = np.frombuffer(b, "<u2", 8 * W, p); p += 16 * W
            if len(d) == 8 * W:
                if not self.got[l, g]: self.got[l, g] = True; self.since = self.clock()
                self.dots[l, r] = d.reshape(8, W); done.add(g)
        if win != self.windows: self.windows = win; done = range(GROUPS)
        for g in done: self.merge(g)
    @staticmethod
    def window(b):
        """(top, height, left, width) of a layer's opaque window, or None."""
        on, y, h, x, w, alpha = struct.unpack_from("<B3x4H3xB", b); return (y, h, x, w) if on == 1 and alpha else None
    def look(self):
        """What remote.message() has to say now."""
        now = self.clock()
        if not self.whole and now - self.since > 1: self.since = now; self.again[0] = self.again[0] + 1 & 7                # something is missing and nothing new comes: everything again
        if self.torn and now - self.t > .06: self.t = now; self.again[1] = self.again[1] + 1 & 3; self.again[2] = self.torn.popleft()
        return 1 | self.again[0] << 1 | self.again[1] << 4 | self.again[2] << 6
    def merge(self, g):
        """As the radio does for its own screen shots: black is transparent, except inside a layer's window."""
        r = slice(8 * g, 8 * g + 8); m = self.dots[0, r].copy()
        for l, w in zip((1, 2), self.windows):
            d = self.dots[l, r]; k = d != 0
            if w: y, h, x, n = w; k[max(y - 8 * g, 0):max(y + h - 8 * g, 0), x:x + n] = True
            np.copyto(m, d, where=k)
        self.im[r] = m; self.new = True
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
