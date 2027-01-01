"""Puts an update file on the radio's SD card over USB, for display/file.c (display 01-95 or later). It does not install it: that is done on the radio, FIRMWARE UPDATE.
usage: sdcard.py FT-710_xxx_Vnnnn.SFL [libft4222.so]          or: sdcard.py --remove FT-710_xxx_Vnnnn.SFL [libft4222.so]
The radio reads the whole file back at the end and says whether it is the same. The viewer must be closed: only one program can read the radio."""
import os, re, struct, sys, time
DATA = 16384; OPEN, WRITE, CLOSE, REMOVE, LEAVE = range(1, 6); ASK = 0x4000
ERRORS = {1: "the radio only takes files called FT-710_xxx.SFL", 2: "no SD card, or it cannot be used, or no such file", 3: "a piece out of order", 4: "it cannot be written: card full or write-protected?", 5: "what is on the card is not what was sent: removed", 6: "the radio heard nothing for 5 s and gave up"}

def sums(b):
    """Two sums of the 32-bit words of b, as the radio does them."""
    import numpy as np
    w = np.frombuffer(b + bytes(-len(b) % 4), "<u4").astype(np.uint64); a = b_ = 0
    for i in range(0, len(w), 65536): c = np.cumsum(w[i:i + 65536]) + np.uint64(a); b_ = b_ + int((c & np.uint64(0xFFFFFFFF)).sum()) & 0xFFFFFFFF; a = int(c[-1]) & 0xFFFFFFFF
    return a, b_

def frame(command, number, arg=0, data=b""):
    d = data.ljust(DATA, b"\0"); h = struct.pack("<2I", command | number << 8 | len(data) << 16, arg); return b"FILE" + h + struct.pack("<2I", *sums(h + d)) + d

class Sender:
    """What goes to the radio, as a stream without gaps: out(n) gives its next bytes; feed() takes what stream.py gives."""
    def __init__(self, name, data=None, clock=time.monotonic):
        import remote
        self.clock = clock; self.data = data; self.number = 0; self.at = 0; self.can = False; self.error = None; self.over = False; self.pos = 0; self.t = clock(); self.last = None
        self.steps = self.plan(name.encode()); self.command = None; self.cur = remote.message(look=ASK)
    def plan(self, name):
        if self.data is None: yield REMOVE, 0, name
        else:
            yield OPEN, len(self.data), name
            for p in range(0, len(self.data), DATA): yield WRITE, p, self.data[p:p + DATA]
            yield CLOSE, 0, struct.pack("<2I", *sums(self.data))
        yield LEAVE, 0, b""
    def next(self):
        self.number = self.number % 255 + 1; self.command, arg, d = next(self.steps); self.cur = frame(self.command, self.number, arg, d); self.pos = 0
    def feed(self, kind, b):
        if kind not in ("block", "status") or self.over: return
        q = b[192 if kind == "status" else 3104:][:16]
        if q[:4] not in (b"RC03", b"RC04"):                                                            # a block now and then comes without it
            if self.clock() - self.t > 2: self.stop("this radio cannot take files over USB: it needs display 01-95 or later")
            return
        self.can = True; done, error, mode, at = struct.unpack("<3BxI", q[8:])
        if q[8:] != self.last: self.last = q[8:]; self.t = self.clock()
        if not self.command: mode and self.next()                                     # it listens
        elif done == self.number and (self.command == LEAVE or mode):
            self.at = at
            if error: self.stop(ERRORS.get(error, "error %d" % error))
            elif self.command == LEAVE: self.stop(None)
            else: self.next()
        elif not mode: self.stop(ERRORS.get(error, "the radio gave up"))
        elif self.clock() - self.t > 15: self.stop("the radio does not go on")
    def stop(self, error): self.error = error; self.over = True
    def out(self, n):
        import remote
        if self.over and self.cur is not None and len(self.cur) != 16: self.cur = remote.message(); self.pos = 0
        k = len(self.cur); s = (self.cur * ((self.pos + n) // k + 1))[self.pos:self.pos + n]; self.pos = (self.pos + n) % k; return s

def main():
    a = sys.argv[1:]; remove = a[:1] == ["--remove"]; a = a[remove:]
    if not a: sys.exit(__doc__)
    path = a.pop(0); name = os.path.basename(path); sys.argv[1:] = a; import reader, stream
    if not re.fullmatch(r"FT-710_[A-Z0-9_.-]{1,28}\.SFL", name): sys.exit(ERRORS[1])
    data = None if remove else open(path, "rb").read()
    d = reader.Ft4222(reader.library()); u = stream.Units(); s = Sender(name, data); t0 = time.monotonic(); shown = 0
    try:
        while not s.over:
            for k, b in u.feed(d.swap(s.out(8192))): s.feed(k, b)
            if not s.can and time.monotonic() - t0 > 5: s.stop("the radio does not answer")
            if data and s.at * 20 // len(data) != shown and s.command == WRITE: shown = s.at * 20 // len(data); print("\r%3d %%" % (5 * shown), end="", flush=True)
        for _ in range(4): d.swap(s.out(8192))
    finally: d.close()
    if s.error: sys.exit("\n" + s.error)
    print("\r%s %s in %.0f s" % (name, "removed" if remove else "is on the card, read back and equal,", time.monotonic() - t0))
if __name__ == "__main__": main()
