"""What of the emulator is C (fast.c), for timed.py and test_boot.py: built if it is newer than what there is, and hooked into an upstream Boot."""
import ctypes, os, subprocess, sys
import unicorn, display_boot_emu as E
from unicorn import arm_const as A

class State(ctypes.Structure):
    """As in fast.c."""
    _fields_ = [(k, ctypes.c_double) for k in ("t", "cost", "slow", "due", "end")] + [("next", ctypes.c_int64), ("unaligned", ctypes.c_uint64)] + [(k, ctypes.c_void_p) for k in ("uc", "start", "rd", "wr", "mrd", "mwr", "hang", "seen")] \
        + [(k, ctypes.c_uint32) for k in ("pc", "prev", "low")] + [(k, ctypes.c_int32) for k in ("spins", "touched", "want", "active", "burst", "hangs", "error", "fault", "reg_pc", "reg_cpsr", "reg_spsr", "reg_lr", "reg_cp")]
def build():
    c, so = "display/fast.c", "out/display/fast.so"; tmp = so + ".%d" % os.getpid()
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(c): subprocess.check_call([sys.executable, "-m", "ziglang", "cc", "-O2", "-ffp-contract=off", "-fno-sanitize=all", "-shared", "-fPIC", "-o", tmp, c]); os.replace(tmp, so)
    return ctypes.PyDLL(os.path.abspath(so))
C = build(); LIB = ctypes.CDLL(os.path.join(os.path.dirname(unicorn.__file__), "lib", "libunicorn.so.2")); address = lambda f: ctypes.cast(f, ctypes.c_void_p).value
def Uc(*k, new=E.Uc):
    """Boot keeps no handle of its hooks, and one of them has to go."""
    uc = new(*k); add = uc.hook_add
    def hook_add(kind, *k, **q):
        h = add(kind, *k, **q)
        if kind == unicorn.UC_HOOK_INTR: uc.calls = h
        return h
    uc.hook_add = hook_add; return uc
E.Uc = Uc

def hook(b, f, kinds, lo=1, hi=0):
    h = ctypes.c_size_t(); e = LIB.uc_hook_add(ctypes.c_void_p(b.S.uc), ctypes.byref(h), ctypes.c_int(kinds), ctypes.c_void_p(address(f)), ctypes.c_void_p(ctypes.addressof(b.S)), ctypes.c_uint64(lo), ctypes.c_uint64(hi)); assert not e, e
def speed_up(b):
    """The calls to the kernel, without Python."""
    b.S = S = State(); uc = b.uc; S.uc = uc._uch.value; S.start, S.rd, S.wr, S.mrd, S.mwr = (address(getattr(LIB, "uc_" + k)) for k in ("emu_start", "reg_read", "reg_write", "mem_read", "mem_write"))
    b.hang = (ctypes.c_uint32 * len(E.HANG))(*E.HANG); S.hang = ctypes.addressof(b.hang); S.hangs = len(E.HANG); S.prev = 1
    for k in ("pc", "cpsr", "spsr", "lr"): setattr(S, "reg_" + k, getattr(A, "UC_ARM_REG_" + k.upper()))
    S.reg_cp = A.UC_ARM_REG_CP_REG; assert E.BASE == 0x20100000; uc.hook_del(uc.calls); hook(b, C.on_call, unicorn.UC_HOOK_INTR)
def watch_blocks(b):
    """b.reached(addresses): which of them, from 0x20100000 to 0x20500000, have been run."""
    seen = (ctypes.c_uint8 * 0x200000)(); b.S.seen = ctypes.addressof(seen); hook(b, C.on_block, unicorn.UC_HOOK_BLOCK); b.reached = lambda k: {x for x in k if 0x20100000 <= x < 0x20500000 and seen[(x - 0x20100000) >> 1]}
