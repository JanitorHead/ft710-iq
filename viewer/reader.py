"""What the radio sends through its FT4222, as it comes, to standard output: SPI master at 60 MHz / 8 = 7.5 MHz, some 6.75 Mbit/s. One program at a time.
From standard input, if it is a pipe: 16-byte messages for display/remote.c. The last one is repeated on the wire back to the radio until another comes; otherwise it only reads.
usage: reader.py [libft4222.so]     without it, $FT4222_LIB, or the library inside the "ft4222" package from PyPI. FTDI's library is not distributed here."""
import ctypes as C, glob, importlib.util, os, select, signal, stat, sys

def library():
    p = os.path.expanduser((sys.argv + [""])[1] or os.environ.get("FT4222_LIB", ""))
    if p: return p
    s = importlib.util.find_spec("ft4222"); found = [f for d in (s.submodule_search_locations if s else []) for f in glob.glob(d + "/**/libft4222.so*", recursive=True)]
    return found[0] if found else sys.exit("libft4222.so not found: pip install ft4222, or give its path")

class Ft4222:
    def __init__(self, path, name=b"FT4222 A"):
        l = self.lib = C.CDLL(path); self.h = C.c_void_p(); self.n = C.c_uint16()
        l.FT_OpenEx.argtypes = [C.c_char_p, C.c_uint32, C.POINTER(C.c_void_p)]; l.FT_SetTimeouts.argtypes = [C.c_void_p, C.c_uint32, C.c_uint32]; l.FT_SetLatencyTimer.argtypes = [C.c_void_p, C.c_ubyte]
        l.FT4222_SPIMaster_Init.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_ubyte]; l.FT4222_SetClock.argtypes = [C.c_void_p, C.c_int]
        l.FT4222_SPIMaster_SingleReadWrite.argtypes = [C.c_void_p, C.c_void_p, C.c_char_p, C.c_uint16, C.POINTER(C.c_uint16), C.c_int]
        l.FT4222_SPIMaster_SingleRead.argtypes = [C.c_void_p, C.c_void_p, C.c_uint16, C.POINTER(C.c_uint16), C.c_int]; l.FT4222_UnInitialize.argtypes = l.FT_Close.argtypes = [C.c_void_p]
        if s := l.FT_OpenEx(name, 2, C.byref(self.h)):                                  # 2: open by description
            sys.exit("the radio's FT4222 cannot be opened (status %d): radio off, SCU-LAN10 off in its menu, another program using it, or no permission for USB device 0403:601c" % s)
        self.call("FT_SetTimeouts", self.h, 100, 100); self.call("FT_SetLatencyTimer", self.h, 2)
        self.call("FT4222_SPIMaster_Init", self.h, 1, 3, 1, 0, 1)                       # one data line, clock / 8, idle high, leading edge, slave select 0
        self.call("FT4222_SetClock", self.h, 0)                                         # 60 MHz
    def call(self, name, *a):
        s = getattr(self.lib, name)(*a)
        if s: raise RuntimeError("%s failed (status %d)" % (name, s))
    def read(self, n, say=None):
        """n bytes; say: 16 bytes that go to the radio meanwhile, over and over."""
        if say: return self.swap(say * (n // 16))
        b = C.create_string_buffer(n); self.call("FT4222_SPIMaster_SingleRead", self.h, b, n, C.byref(self.n), 0); return b.raw[:self.n.value]
    def swap(self, out):
        """As many bytes as go to the radio."""
        b = C.create_string_buffer(len(out)); self.call("FT4222_SPIMaster_SingleReadWrite", self.h, b, out, len(out), C.byref(self.n), 0); return b.raw[:self.n.value]
    def close(self): self.lib.FT4222_UnInitialize(self.h); self.lib.FT_Close(self.h)

if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0)); d = Ft4222(library()); say = None; pipe = stat.S_ISFIFO(os.fstat(0).st_mode)
    try:
        while True:
            if pipe and select.select([0], [], [], 0)[0]:
                m = os.read(0, 65536); pipe = bool(m); say = m[-16:] if len(m) >= 16 and len(m) % 16 == 0 else None       # closed: let go
            sys.stdout.buffer.write(d.read(16384, say)); sys.stdout.buffer.flush()
    except (BrokenPipeError, KeyboardInterrupt): pass
    finally: d.close()
