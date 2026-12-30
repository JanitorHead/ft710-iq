"""Patch configuration bits of the SDR image and rebuild every checksum (frame ECC, config CRC, header CRC-32/BZIP2)."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../upstream/tools"))
import xc7_db, xbit_parse

def _tab(poly):
    t = []
    for i in range(256):
        c = i
        for _ in range(8): c = c >> 1 ^ (poly if c & 1 else 0)
        t.append(c)
    return t
_C = _tab(0x82F63B78)
_A = [xbit_parse._crc_step(c, 0, 5) for c in range(32)]
def crc_word(crc, addr, w):
    for s in (0, 8, 16, 24): crc = crc >> 8 ^ _C[(crc ^ w >> s) & 255]
    return crc >> 5 ^ xbit_parse._crc_step((crc ^ addr) & 31, 0, 5)

def frame_ecc(fr):
    e = 0
    for i, w in enumerate(fr):
        if i == 50: w &= 0xFFFFE000
        base = i * 32 + (0x1360 if i > 0x25 else 0x1340 if i > 6 else 0x1320)
        while w:
            b = w & -w; e ^= base + b.bit_length() - 1; w ^= b
    v = e & 0xFFF
    return (e & 0xFFF) | ((bin(e).count("1") & 1) << 12)

_B = []
for i in range(256):
    c = i << 24
    for _ in range(8): c = (c << 1 ^ (0x04C11DB7 if c >> 31 else 0)) & 0xFFFFFFFF
    _B.append(c)
def crc_bzip2(b):
    c = 0xFFFFFFFF; T = _B
    for x in b: c = (c << 8 & 0xFFFFFFFF) ^ T[c >> 24 ^ x]
    return c ^ 0xFFFFFFFF

class Image(xc7_db.Bitstream):
    def __init__(self, path, db=os.environ.get("PRJXRAY_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../tools/prjxray-db/artix7")), part="xc7a50tcpg236-1"):
        super().__init__(path, db, part); self.raw = bytearray(open(path, "rb").read())
        _, self.pk = xbit_parse.parse(bytes(self.raw))
        self.fd = max((p for p in self.pk if p.reg == 2 and p.op == 2), key=lambda p: p.count).off + 4
        self.pos = {f: self.fd + 404 * i for i, f in enumerate(self.seq) if f is not None}; self.seg = {}; self.changed = set()
        # Vivado leaves the ECC field 0 in BRAM content frames and in two logic frames: those stay as they are
        self.noecc = {f for f in self.pos if f >> 23 == 1 or (self.frame(f)[50] & 0x1FFF) != frame_ecc(self.frame(f))}
    def frame(self, far): return list(struct.unpack_from(">101I", self.raw, self.pos[far]))
    def setbit(self, far, word, bit, v):
        o = self.pos[far] + 4 * word; w, = struct.unpack_from(">I", self.raw, o); n = w | 1 << bit if v else w & ~(1 << bit)
        if n != w: struct.pack_into(">I", self.raw, o, n); self.changed.add(far)
        return n != w
    def feature(self, tile, feat, value=1, bus="CLB_IO_CLK"):
        """Set (value=1: exact pattern) or clear (value=0: positive bits to 0) one segbits feature of a tile."""
        g = self.tilegrid[tile]; t = g["type"].lower()
        if (t, bus) not in self.seg: self.seg[t, bus] = xc7_db.load_segbits(os.path.join(self.dbdir, "segbits_%s%s.db" % (t, ".block_ram" if bus == "BLOCK_RAM" else "")))
        inf = g["bits"][bus]; base = int(inf["baseaddr"], 16); n = 0
        for fo, bo, neg in self.seg[t, bus][g["type"] + "." + feat]:
            if not value and neg: continue
            n += self.setbit(base + fo, inf["offset"] + bo // 32, bo % 32, value and not neg)
        return n
    def seal(self, frames=None):
        """Recompute ECC of the given frames (default: the changed ones), then CRC register writes and the header CRC."""
        for far in (self.changed if frames is None else frames):
            if far in self.noecc: continue
            fr = self.frame(far); struct.pack_into(">I", self.raw, self.pos[far] + 200, fr[50] & 0xFFFFE000 | frame_ecc(fr))
        crc = 0; _, pk = xbit_parse.parse(bytes(self.raw))
        for p in pk:
            if p.op != 2 or p.type not in (1, 2): continue
            if p.reg == 0: struct.pack_into(">I", self.raw, p.off + 4, crc); crc = 0; continue
            for w in p.data: crc = crc_word(crc, p.reg & 31, w)
            if p.reg == 4 and p.data and p.data[0] == 7: crc = 0
        struct.pack_into(">I", self.raw, 0, crc_bzip2(self.raw[0x1000:]))
        return bytes(self.raw)

if __name__ == "__main__":
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../upstream/build/FT-710_SDR_V0104.bin"); im = Image(src); o = bytes(im.raw)
    bad = sum((im.frame(f)[50] & 0x1FFF) != frame_ecc(im.frame(f)) for f in im.pos)
    print("frames", len(im.pos), "without ECC", bad, "of them outside BRAM content", [hex(f) for f in im.noecc if f >> 23 == 0])
    # wipe every checksum first, so an identical result proves they are really recomputed
    for f in set(im.pos) - im.noecc: im.raw[im.pos[f] + 202] &= 0xE0; im.raw[im.pos[f] + 203] = 0
    im.raw[0:4] = b"\0\0\0\0"; ncrc = [p.off + 4 for p in im.pk if p.reg == 0 and p.op == 2 and p.type == 1]
    for q in ncrc: im.raw[q:q + 4] = b"\0\0\0\0"
    print("CRC writes", len(ncrc), "wiped image differs:", bytes(im.raw) != o); r = im.seal(im.pos); print("resealed == original:", r == o)
    if r != o: d = [i for i in range(len(o)) if r[i] != o[i]]; print(len(d), "bytes differ", [hex(x) for x in d[:12]])
