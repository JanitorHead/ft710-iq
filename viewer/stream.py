"""The byte stream the FT-710 sends to the PC, cut into its units, whatever the mode (display/relay.c). Shared by the viewer, radio/ and display/timed.py.
"fpga": 1,700 bytes of the SDR streamer (fpga/stream.v); "status": 1,184 bytes of the DISPLAY; "block": the firmware's own 4,096 bytes (normal mode);
"screen": a packet of display/screen.c, which come only if asked for, and "torn" the 8 first bytes of one that did not arrive well."""
TAIL = b"\xff\x01\xee\x01" * 4; MARK = b"\xa5\xc3"; SCREEN = b"SCR2"

def header(b, p, trace):
    """Is there a header word at p? of a frame with a trace before it (bit 21) or of a whole one."""
    return b[p + 2:p + 4] == MARK and b[p] > 0xEF and b[p + 1] >> 1 & 7 == (7 if trace else 6)

def shifted(raw, s):
    """The stream seen s bits later."""
    if not s: return raw
    import numpy as np
    a = np.frombuffer(raw, np.uint8); return (a[:-1] << s | a[1:] >> 8 - s).astype(np.uint8).tobytes()

def score(b): return b.count(TAIL) * 3 + sum(header(b, i - 2, t) for m in [MARK] for t in (False, True) for i in find_all(b, m))

def find_all(b, m):
    i = b.find(m, 2)
    while i >= 0: yield i; i = b.find(m, i + 1)

def start(b, p): return header(b, p, False) or header(b, p + 850, True) or b[p + 1168:p + 1184] == TAIL

def packet(b, p):
    """Size of the packet of the screen at p, or 0."""
    n = b[p + 4] | b[p + 5] << 8; return n if b[p:p + 4] == SCREEN and 56 <= n <= 16384 and not n & 3 and not b[p + 7] else 0

def intact(f):
    import numpy as np
    w = np.frombuffer(f, "<u4"); d = w[3:].astype(np.uint64); m = 0xFFFFFFFF; return (int(d.sum()) & m) ^ (int((d * np.arange(len(d), 0, -1, dtype=np.uint64)).sum()) & m) == int(w[2])

def mend(f):
    """A packet of the screen with one byte too many somewhere, as happens with the link full: f is that and the byte after it. All the places are tried at once: the words before are right, those after are right one byte later. None if it is not that."""
    import numpy as np
    n = len(f) - 1; w, v = (np.frombuffer(f, "<u4", n // 4 - 3, k).astype(np.uint64) for k in (12, 13)); x = np.arange(len(w), 0, -1, dtype=np.uint64); m = np.uint64(0xFFFFFFFF); c = np.uint64(int.from_bytes(f[8:12], "little"))
    before = lambda a: np.concatenate([[np.uint64(0)], np.cumsum(a)[:-1]]); after = lambda a: a.sum() - np.cumsum(a); a = before(w) + after(v); b = before(w * x & m) + after(v * x & m)
    for j in range(4):
        low = np.uint64((1 << 8 * j) - 1); y = w & low | v & ~low & m; k = np.flatnonzero((a + y & m ^ (b + y * x & m)) == c)
        if len(k): k = 12 + 4 * int(k[0]) + j; return f[:k] + f[k + 1:]
def repair(f):
    """A frame longer than 1,700 bytes. Either the bytes too many come after a whole frame, as with the screen on the link too; or the radio's transmitter ran dry and they got into it, most of them FF.
    Take out, one by one, the one that leaves the most sensible words: the last one, an FF, or where the exponents of the words stop making sense unless they are read one byte later."""
    import numpy as np
    def sense(k):
        w = words(f[:k] + f[k + 1:])[0]; e = (w >> np.uint64(32)).astype(int); m = (w & np.uint64(0xFFFFE)) == 0xA5C3E; d = e[e < 15]; return 5 * int((m & (e == 15)).sum()) - 20 * int((~m & (e == 15)).sum()) - int(np.abs(np.diff(d)).sum())
    first = 0 if header(f, 0, False) else 850; n = (1696 - first) // 9 * 2; at = first + np.arange(n) * 9 // 2
    while len(f) > 1700:
        d = np.frombuffer(f, np.uint8); e = [np.where(np.arange(n) % 2, d[at + k] & 15, d[at + k] >> 4).astype(int) for k in (0, 1)]; usual = np.bincount(np.concatenate(e)).argmax(); cost = [np.minimum(np.abs(x - usual), 8) ** 2 for x in e]
        if not any(f[1697:1700]) and cost[0][-20:].sum() < 40: return f[:1700]      # it ends where it should, and its last words make sense
        q = int(at[np.argmin(np.cumsum(cost[0]) - np.cumsum(cost[1]))]); c = [len(f) - 1, *(k for k in range(first + 4, len(f)) if f[k] == 0xFF and f[k - 1] != 0xFF), *range(max(first + 4, q - 4), min(q + 14, len(f)))]
        k = max(c, key=sense); f = f[:k] + f[k + 1:]
    return f

class Units:
    """At 7.5 MHz the link sometimes slips a bit (seen in the radio on 2026-12-30) and stays so until the reader restarts: the bit offset is found and followed here."""
    def __init__(self): self.raw = b""; self.s = 0; self.fill = self.junk = self.slips = self.run = self.mended = self.at = self.next = 0         # filler and unrecognised bytes, bit slips seen; unrecognised bytes in a row
    def feed(self, data):
        """[(kind, bytes)] of the whole units available."""
        raw = self.raw + data; b = shifted(raw, self.s); p = 0; out = []; n = len(b); nxt = [0] * 5            # nxt: where the next mark of each kind puts the start of a unit
        while n - p >= 4096:
            k = 0
            if header(b, p, False) or header(b, p + 850, True):
                k = 1700                                                # it ends in zeros: with j bytes too many, j of them come after it
                k += next((j for j in (1, 2, 3) if b[p + 1700:p + 1700 + j] == bytes(j) and not start(b, p + 1700) and (b[p + 1700 + j] == 0xFF or start(b, p + 1700 + j))), 0)
                if k == 1700 and any(b[p + 1697:p + 1700]): k += next((j for j in (1, 2, 3) if not any(b[p + 1697 + j:p + 1700 + j])), 0)      # its zeros come later: bytes too many inside
                self.mended += k > 1700; out.append(("fpga", b[p:p + 1700] if k == 1700 else repair(b[p:p + k])))
            elif b[p + 1168:p + 1184] == TAIL and b[p + 160:p + 164] == b"IQ30": out.append(("status", b[p:p + 1184])); k = 1184
            elif b[p + 4080:p + 4096] == TAIL and b[p + 850:p + 1690] == bytes(840) and b.find(b"IQ30", p, p + 4096) in (-1, p + 3072): out.append(("block", b[p:p + 4096])); k = 4096      # otherwise: a status block after something unrecognised
            elif k := packet(b, p):
                if n - p < k + 4200: break
                if intact(b[p:p + k]): out.append(("screen", b[p:p + k]))
                elif g := mend(b[p:p + k + 1]): out.append(("screen", g)); k += 1; self.mended += 1
                else: out.append(("torn", b[p:p + 8])); k = next((q for q in range(k - 8, k + 64) if start(b, p + q) or packet(b, p + q) or b[p + q + 4080:p + q + 4096] == TAIL), 8)
            elif b[p] == 0xFF: k = 1; self.fill += 1
            else:
                if (n - p >= 12000 or self.run > 12000) and self.at + p >= self.next:      # enough to tell whether it is a slip; it is slow, so once every 64,000 bytes at most
                    self.next = self.at + p + 64000; q = raw[p:p + 16000]; v = [score(shifted(q, r)) for r in range(8)]; best = v.index(max(v))
                    if best != self.s and v[best] >= 2 and v[best] > 2 * v[self.s]:
                        self.s = best; self.slips += 1; self.run = 0; raw = raw[p:]; self.at += p; b = shifted(raw, best); p = 0; n = len(b); nxt = [0] * 5; continue
                elif not self.run and n - p < 12000 and score(b[p:]) == 0: break          # wait for more before giving anything up
                for j, (m, d) in enumerate(((MARK, 2), (MARK, 852), (TAIL, 1168), (TAIL, 4080), (SCREEN, 0))):      # lost: go to the next place where a unit could start
                    if nxt[j] <= p: i = b.find(m, p + 1 + d); nxt[j] = i - d if i >= 0 else n
                c = [i for i in nxt if i < n]; f = b.find(b"\xff", p + 1)
                q = min(c + [f] if f >= 0 else c, default=n - 4095); k = max(1, min(q, n - 4095) - p); self.junk += k; self.run += k; p += k; continue
            if k > 1: self.run = 0
            p += k
        self.raw = raw[p:]; self.at += p; return out

def words(frame):
    """36-bit words of the streamer in a frame, as a numpy array, header first; and the trace part (850 bytes) or None."""
    import numpy as np
    tr = not header(frame, 0, False); d = np.frombuffer(frame, np.uint8, offset=850 if tr else 0); n = 188 if tr else 377
    n &= ~1; x = d[:n // 2 * 9].reshape(-1, 9).astype(np.uint64); w = np.empty(n, np.uint64)
    hi = lambda c: x[:, c]
    w[0::2] = hi(0) << np.uint64(28) | hi(1) << np.uint64(20) | hi(2) << np.uint64(12) | hi(3) << np.uint64(4) | hi(4) >> np.uint64(4)
    w[1::2] = (hi(4) & np.uint64(15)) << np.uint64(32) | hi(5) << np.uint64(24) | hi(6) << np.uint64(16) | hi(7) << np.uint64(8) | hi(8)
    if not tr: l = d[376 // 2 * 9:]; w = np.append(w, np.uint64(int(l[0]) << 28 | int(l[1]) << 20 | int(l[2]) << 12 | int(l[3]) << 4 | int(l[4]) >> 4))
    return w, frame[:850] if tr else None

class Samples:
    """Turns "fpga" frames into complex samples. feed() -> list of (samples, new run): a new run starts after samples were lost."""
    def __init__(self): self.fc = None; self.lost = 0; self.gap = True; self.wide = self.turbo = None; self.bad = 0
    def feed(self, frame):
        import numpy as np
        w, trace = words(frame); h = int(w[0]); fc = h >> 24 & 255
        if h >> 32 != 15 or not h >> 23 & 1: self.bad += 1; self.gap = True; return [], trace
        if self.fc is not None and fc != self.fc + 1 & 255: self.lost += (fc - self.fc - 1) & 255; self.gap = True
        self.fc = fc; self.turbo = h >> 20 & 1; self.wide = h & 1; e = (w >> np.uint64(32)).astype(np.int64); out = []; cut = np.flatnonzero((e == 15) & (w >> np.uint64(22) & np.uint64(3) == 0))    # samples lost there
        for a, z in zip([1, *(cut + 1)], [*cut, len(w)]):
            v = w[a:z][e[a:z] < 15]; s = 2. ** -e[a:z][e[a:z] < 15]; f = [(v >> np.uint64(k) & np.uint64(255)).astype(np.uint8) for k in (24, 16, 8, 0)]
            if self.wide: hi = lambda x: x.view(np.int8).astype(np.float64) * 256; x = (hi(f[0]) + f[2] + .5 + 1j * (hi(f[1]) + f[3] + .5)) * s / 32768      # the FPGA cuts downwards: without the half step there is a false line in the centre
            else: g = [(y.view(np.int8) + .5) * s / 128 for y in f]; x = np.empty(2 * len(v), np.complex128); x[0::2] = g[0] + 1j * g[1]; x[1::2] = g[2] + 1j * g[3]
            if len(x): out.append((x.astype(np.complex64), self.gap)); self.gap = False
            if z < len(w): self.gap = True
        return out, trace
