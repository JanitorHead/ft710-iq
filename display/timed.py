"""The DISPLAY's real firmware (kernel, tasks and interrupts) in upstream's boot emulator, with the FPGA, the PC and MAIN attached in
simulated time. Shows whether the relay leaves the serial link with MAIN alive, and writes what the PC would read.
usage: timed.py IMAGE.bin SECONDS OUT.bin [seed] [--mode turbo|slow|normal] [--slow NS] [--off SECONDS] [--nopc A B] [--overrun SECONDS] [--race SHARE] [--late US] [--cut SECONDS BYTES]
--mode: what the FPGA sends (fpga/stream.v: 435 or 300 frames/s, 70 or 375 us apart; normal: Yaesu's own); --race: share of the FPGA frames whose DMA-end interrupt comes
after the select line's (only 0.2 us apart); --off: normal frames for 0.7 s; --nopc: the PC reads nothing from A to B; --overrun: the serial FIFO overflows once;
--cut: the FPGA link loses that many bytes in one frame at that time and in another every 0.2 s after it, and one more with an SPI overrun;
--remote: the PC also drives the panel (display/remote.c), with the script in SCRIPT;
--late: every interrupt of the FPGA link is served this much later.
Model: 400 MHz CPU at 2 cycles per instruction; every access to the uncached mirror 0x60000000.. or to a peripheral costs NS more
(default 300: from about 180 the first relay freezes the link as it did in the radio). RSPI2 receives from
the moment it is on, also from the middle of a frame (and then with the bits out of step), until the DMA has its 1,700 bytes.
PC: reads without pause, 6.75 Mbit/s; it gets FF when the DMA is not ready 8 bytes after the end of a unit.
MAIN: a status frame every 40 ms, 31.8 us per byte, sent again after 30 ms without ACK, 3 times. SCIF5: 16-byte FIFO; an overrun stops the
reception until SCLSR is cleared, as the manual says."""
import argparse, collections, os, random, struct, sys, time
sys.path[:0] = ["upstream/tools", "viewer"]; import remote, stream; import display_boot_emu as E
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_CODE, arm_const as A
E.LIBSPACE_END = 0
p = argparse.ArgumentParser(); p.add_argument("image"); p.add_argument("seconds", type=float); p.add_argument("out"); p.add_argument("seed", type=int, nargs="?", default=1)
p.add_argument("--slow", type=float, default=300); p.add_argument("--off", type=float); p.add_argument("--overrun", type=float); p.add_argument("--mode", default="turbo", choices=("turbo", "slow", "normal")); p.add_argument("--late", type=float, default=0.); p.add_argument("--race", type=float, default=0.); p.add_argument("--nopc", type=float, nargs=2); p.add_argument("--cut", type=float, nargs=2); p.add_argument("--remote", action="store_true"); p.add_argument("--boot", type=int, default=150); a = p.parse_args()
GICD, GICC = 0xE8201000, 0xE8202000; RXI, TXI, TICK, MS, SDR_DONE, PC_DONE, SDR_SS = 0xF3, 0xF4, 0x86, 0x87, 0x2E, 0x32, 0x217
D = 18.432e6; T = b"\xff\x01\xee\x01" * 4; PCB = 8 / 6.75e6; BYTE = 11 / 345600

class Radio(E.Boot):
    live = False
    def __init__(self, *k):
        self.enabled = set(); self.prio = {}; self.pend = set(); self.active = []; super().__init__(*k)
    # --- registers with a meaning
    def on_io_read(self, uc, off, size, base):
        x = base + off
        if GICD + 0x400 <= x < GICD + 0x800: return self.io.get(x, 0)
        if not self.live: return super().on_io_read(uc, off, size, base)
        self.cost += 1
        if x == E.ICCIAR:
            i = self.pick(); i = 1023 if i is None else i
            if i != 1023: self.active.append(i); self.pend.discard(i)
            return i
        if x == GICD + 0x240: return int(SDR_SS in self.pend) << 23
        if x == GICC + 0x14: return self.prio.get(self.active[-1], 0) if self.active else 0xF8
        if x == 0xE8009810: return 0x60 | (2 if self.fifo else 0)
        if x == 0xE8009814: return self.fifo.popleft() if self.fifo else 0
        if x == 0xE8009824: return int(self.orer)
        if x == 0xE8009808: return self.io.get(x, 0xF8)
        if x == 0xE800D803: return 0xA0 | self.ovrf
        if x == 0xE800C803: self.mosi(); return 0xA0 | self.over0
        if x == 0xE800C822: self.mosi(); return len(self.rx0)
        if x == 0xE800C804: return self.rx0.pop(0) if self.rx0 else 0
        if x & 0xFFFFF000 == 0xFCFEE000: return {0x24: 0xE8, 0x04: self.rng.getrandbits(8)}.get(x & 0xFF, self.io.get(x, 0))     # I2C of the touch panel: always ready
        return self.io.get(x, 0) if (x & 0xFFFFF000) in (0xE8200000, 0xE8201000, 0xE8202000, 0xE8009000, 0xE800D000, 0xE800C000) else super().on_io_read(uc, off, size, base)
    def on_io_write(self, uc, off, size, v, base):
        x = base + off; super().on_io_write(uc, off, size, v, base)
        if GICD + 0x100 <= x < GICD + 0x200:
            ids = {(x - GICD & 0x7F) * 8 + b for b in range(8 * size) if v >> b & 1}; self.enabled = self.enabled | ids if x < GICD + 0x180 else self.enabled - ids
        elif GICD + 0x400 <= x < GICD + 0x800:
            for k in range(size): self.prio[x - GICD - 0x400 + k] = v >> 8 * k & 255
        if not self.live: return
        self.cost += 1
        if x == GICC + 0x10 and self.active: self.active.pop()
        elif x == 0xE800980C: self.to_main.append((self.t, v & 255))
        elif x == 0xE8009824 and not v & 1: self.cleared += self.orer; self.orer = False
        elif x == 0xE800C803 and not v & 1: self.over0 = False; self.at0 = int(self.t / PCB) + 1
        elif x == 0xE800D803: self.ovrf &= v; self.listen()
        elif x == 0xE800D800:
            if self.spe and not v & 0x40: self.keep(); self.token += 1
            on = not self.spe and v & 0x40; self.spe = bool(v & 0x40); self.ready()
            if on: self.listen()
        elif x == 0xE8200168:
            if v & 1 and not self.dma5: self.buf = b""
            self.dma5 = (self.dma5 or bool(v & 1)) and not v & 2; self.dst = self.io.get(0xE8200144, 0x605C00A0) if v & 1 else self.dst; self.io[x] = 0; self.ready(); self.listen()
        elif x == 0xE8200468:
            if v & 1 and not self.dma9: self.dma9 = True; self.src = self.io.get(0xE8200440, 0); self.len = self.io.get(0xE8200448, 0); self.sent.add((self.src, self.len)); self.pc_ready()
            if v & 2: self.dma9 = False
            self.io[x] = 0
    rx0 = []; over0 = False; at0 = 0
    def mosi(self):
        """Bytes the PC has written since the last look: 32 at most, then an overrun until it is cleared."""
        n = int(self.t / PCB); m = min(n - self.at0, 32 - len(self.rx0)) if not self.over0 else 0
        if m > 0: s = said(self.at0 * PCB); q = int.from_bytes((s * 6)[self.at0 % 16:][:m + 1], "big"); self.rx0 += list((q >> 5 & (1 << 8 * m) - 1).to_bytes(m, "big")); self.at0 += m      # three bits late, as if the link had slipped
        if n > self.at0 and len(self.rx0) == 32: self.over0 = True
    def ready(self):
        if self.spe and self.dma5 and self.ended is not None: self.wait.append(self.t - self.ended); self.ended = None
    def pick(self):
        run = self.prio.get(self.active[-1], 0) if self.active else 0x100
        c = [(self.prio.get(i, 0xF8), i) for i in self.pend | ({RXI} if self.fifo else set()) | ({TXI} if self.io.get(0xE8009808, 0) & 0x80 else set()) if i in self.enabled]
        return min(c)[1] if c and min(c)[0] < run else None
    def irq(self):
        if not self.live: return super().irq()
        uc = self.uc; cpsr = uc.reg_read(A.UC_ARM_REG_CPSR)
        if cpsr & 0x80 or self.pick() is None: return False
        pc = uc.reg_read(A.UC_ARM_REG_PC); uc.reg_write(A.UC_ARM_REG_CPSR, cpsr & ~0x3F | 0x92); uc.reg_write(A.UC_ARM_REG_SPSR, cpsr); uc.reg_write(A.UC_ARM_REG_LR, pc + 4); uc.reg_write(A.UC_ARM_REG_PC, self.vbar() + 0x18); return True
    # --- the world
    def attach(self):
        self.rnd = random.Random(1); self.live = True; self.io[0xE8200144] = 0x605C00A0; self.t = 0.; self.cost = 0; self.fifo = collections.deque(); self.orer = False; self.cleared = 0; self.overruns = 0; self.spe = self.dma5 = self.dma9 = True; self.src = 0x60501000; self.len = 4096; self.to_main = []; self.pend = set(); self.active = []; self.io[0xE8009808] = 0xF8 & ~0x80
        def acc(uc, kind, addr, size, v, u): self.cost += 1
        self.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, acc, begin=0x60000000, end=0x609FFFFF)
        self.enabled |= {RXI, SDR_DONE, PC_DONE, SDR_SS, TICK, MS}
        rd = lambda x: int.from_bytes(self.uc.mem_read(x, 4), "little"); self.top = next(rd(t) for t in (rd(0x208DBBA0 + 4 * k) for k in range(64)) if t and any(0x20112288 <= rd(rd(t) + 4 * i) < 0x20112450 for i in range(40))); self.low = self.top
        def stack(uc, kind, addr, size, v, u): self.low = min(self.low, addr)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, stack, begin=self.top - 0x180, end=self.top)
        if a.remote:                                                             # the panel as in use, not starting up: GUI link up, main screen, no mouse button latched
            self.calls = []; uc = self.uc; uc.mem_write(0x20800495, b"\1"); uc.mem_write(0x208F0B2A, b"\x20"); uc.mem_write(0x20800030, bytes(48)); reg = lambda k: uc.reg_read((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1)[k])
            for at, what in ((0x20102348, "finger down"), (0x2010239C, "finger up"), (0x20113294, "key"), (0x20115B04, "knob")):
                uc.hook_add(UC_HOOK_CODE, lambda u, pc, n, w: 0x2042BC10 <= uc.reg_read(A.UC_ARM_REG_LR) < 0x20430000 and self.calls.append((round(self.t, 2), w, *([reg(0), reg(1)] if w in ("finger down", "key") else list(uc.mem_read(reg(0), 2)) if w == "knob" else []))), what, begin=at, end=at)
        self.uc.mem_write(0x605C0C60, SDMAP); self.panel = []; self.sent = set()
        self.next_cut = a.cut[0] if a.cut else 0.; self.wait = []; self.ev = []; self.n = collections.Counter(); self.frame = 0; self.lost = []; self.kept = []; self.acks = []; self.boot_error = None
        if a.remote: self.at(3.55, lambda: (self.uc.mem_write(0x208F0B2A, b"\x40"), self.uc.mem_write(0x208F0BC6, b"\2"), self.uc.mem_write(0x208F0C46 + 2 * 45, b"FIRMWARE UPDATE      ")))
        self.at(.0001, self.tick); self.at(.0002, self.ms); self.at(.0003, self.sdr_start); self.tend = .0123; self.wire = []; self.fc = 0; self.at(.0123, self.pc_ready); self.at(.02, self.main_send)
        if a.overrun: self.at(a.overrun, self.flood)
    def at(self, dt, f, *k): self.n["ev"] += 1; self.ev.append((self.t + dt, self.n["ev"], f, k))
    def tick(self): self.pend.add(TICK); self.at(.01, self.tick)
    def ms(self): self.pend.add(MS); self.at(.001, self.ms)
    def sdr_start(self):
        """Next FPGA frame: (kind, seconds long, gap after it)."""
        if self.kept: self.panel.append((self.kept[-1], bytes(self.uc.mem_read(0x204832BB, 850))))
        off = a.off and a.off <= self.t < a.off + .7; k = self.frame; self.frame += 1; tr = bytes((k * 7 + i) & 255 for i in range(850)); mode = "normal" if off else a.mode
        if mode == "normal": f = tr + b"\xCC" * 850; n, g = 435232 / D, 179168 / D
        else:
            turbo = mode == "turbo"; self.fc = self.fc + 1 & 255; half = self.fc_n % (29 if turbo else 10) == 0; self.fc_n += 1; last = self.fc_n % (29 if turbo else 10) == 0
            h = (15 << 32 | self.fc << 24 | 3 << 22 | half << 21 | turbo << 20 | 0xA5C3E) << 4; r = h.to_bytes(5, "big")
            f = tr + r + self.rnd.randbytes(845) if half else r + self.rnd.randbytes(1695)
            n = (27200 + 6800 * (3 if turbo else 4)) / D if half else 13600 * (3 if turbo else 4) / D; g = ((136.1 if last else 70.) if turbo else (444.2 if last else 374.6)) * 1e-6
        self.at(n + g, self.sdr_start); self.at(n + 2e-7, self.sdr_end, k); FR[k] = f; self.byte = n / 1700
        if a.cut and self.t >= self.next_cut and mode != "normal": q = self.rnd.randrange(900, 1500); f = f[:q] + f[q + int(a.cut[1]):]; self.next_cut = self.t + .2; self.n["frames cut"] += 1
        self.cur = (k, self.t, f); self.listen()
    fc_n = 0; dst = 0x605C00A0; ended = None
    cur = None; buf = b""; token = 0; i0 = 0; ovrf = 0; first = True
    def listen(self):
        """Reception goes on from here: how far does the DMA get in this frame?"""
        if not (self.spe and self.dma5 and self.cur) or self.ovrf: return
        k, t0, f = self.cur; i = max(0, int((self.t - t0) / self.byte + .999)); self.i0 = i; self.token += 1; need = 1700 - len(self.buf)
        self.part = f if i == 0 else bytes((x << 3 | y >> 5) & 255 for x, y in zip(f, f[1:] + b"\0"))      # started in the middle of a byte
        if len(f) - i >= need: self.at(max(0., t0 + (i + need) * self.byte - self.t), self.sdr_full, self.token, self.part[i:i + need])
    def keep(self):
        """What the DMA has of the present frame when the reception stops or the frame ends."""
        if self.spe and self.dma5 and self.cur and not self.ovrf: self.buf = (self.buf + self.part[self.i0:min(len(self.cur[2]), int((self.t - self.cur[1]) / self.byte))])[:1700]
    def sdr_full(self, token, part):
        if token != self.token: return
        b = self.buf + part; self.buf = b""; self.ended = self.t; self.dma5 = False; self.uc.mem_write(self.dst, b); self.token += 1; k = self.cur[0]
        if b == FR[k]: self.kept.append(k)
        if self.rnd.random() < a.race: self.at(4e-6 + a.late * 1e-6, lambda: self.pend.add(SDR_DONE)); self.n["interrupts crossed"] += 1
        else: self.at(a.late * 1e-6, lambda: self.pend.add(SDR_DONE)) if a.late else self.pend.add(SDR_DONE)
    def sdr_end(self, k):
        self.keep(); self.token += 1; self.cur = None
        if not self.kept or self.kept[-1] != k: self.lost.append((k, self.t))
        if a.cut and self.first and self.t > a.cut[0] + .5: self.first = False; self.ovrf = 1; self.n["SPI overruns"] += 1
        self.at(a.late * 1e-6, lambda: self.pend.add(SDR_SS)) if a.late else self.pend.add(SDR_SS)
    def pc_ready(self):
        """The DMA has just been armed (or the PC starts): the unit goes out right behind the last one, or after some FF."""
        if a.nopc and a.nopc[0] <= self.t < a.nopc[1]: self.at(a.nopc[1] - self.t, self.pc_ready); return
        late = int((self.t - self.tend) / PCB) - 8; ff = max(0, late); self.wire.append(b"\xff" * ff); self.n["FF bytes"] += ff; self.worst_ff = max(self.worst_ff, ff)
        start = max(self.tend, self.t if ff else 0.); self.tend = start + self.len * PCB; self.at(max(1e-7, self.tend - 8 * PCB - self.t), self.pc_end, self.src, self.len, bytes(self.uc.mem_read(self.src, self.len)))
    worst_ff = 0
    def pc_end(self, src, n, before):
        b = bytes(self.uc.mem_read(src, n))
        if n == 6800 and b != before: self.n["ring overwritten while it was being sent"] += 1
        self.wire.append(b); self.dma9 = False; self.pend.add(PC_DONE)
    def main_send(self, tries=0, again=False):
        if not again: self.at(.04, self.main_send); self.n["MAIN frames"] += 1; self.sm = self.n["MAIN frames"] % 100
        s = bytearray(STATUS); s[94] = self.sm; m = b"\x20" + bytes(s); m += bytes([sum(m) & 255]); self.ack0 = len(self.to_main)
        for i, c in enumerate(m): self.at(BYTE * (i + 1), self.rx, c)
        self.at(BYTE * len(m) + .03, self.main_ack, tries)
    def main_ack(self, tries):
        if any(c == 6 for _, c in self.to_main[self.ack0:]): self.n["acknowledged"] += 1; self.last_ack = self.t; return
        if tries < 3: self.n["sent again"] += 1; self.main_send(tries + 1, True)
        else: self.n["given up"] += 1
    def rx(self, c):
        if self.orer: self.n["bytes lost"] += 1
        elif len(self.fifo) == 16: self.orer = True; self.n["overruns"] += 1; self.n.setdefault("first overrun at ms", int(self.t * 1000))
        else: self.fifo.append(c)
    def flood(self):
        for _ in range(17 - len(self.fifo)): self.rx(0)
    def go(self, seconds):
        uc = self.uc; pc = self.pc; wall = time.time(); prev = None; spins = 0; worst = 0.; since = None
        while self.t < seconds:
            step = 24
            self.cost = 0; uc.emu_start(pc, 0, count=step); pc = uc.reg_read(A.UC_ARM_REG_PC); self.t += (step * 5 + self.cost * a.slow) * 1e-9
            if 0x2011FE00 <= pc < 0x20120400: uc.mem_write(0x20800454, b"\1" * 12)      # and its interrupts
            if pc in E.HANG: self.boot_error = E.HANG[pc]; break
            while self.t >= min(self.ev)[0]: e = min(self.ev); self.ev.remove(e); e[2](*e[3])
            if self.active and since is None: since = self.t
            if not self.active and since is not None: worst = max(worst, self.t - since); since = None
            took = self.irq()
            # the idle loop of main: nothing to run until the next event
            if not took and not self.active and pc & ~0x7F == prev and self.cost < 4: spins += 1
            else: spins = 0
            prev = pc & ~0x7F
            if spins > 60: self.t = max(self.t, min(self.ev)[0])
            pc = uc.reg_read(A.UC_ARM_REG_PC)
            if uc.reg_read(A.UC_ARM_REG_CPSR) & 0x20: pc |= 1
        self.worst = worst; self.wall = time.time() - wall

SCRIPT = [(0, {}), (.6, dict(x=66, y=450, down=1)), (.7, {}), (.9, dict(key=0x30F)), (1., {}), (1.1, dict(key=0x302)), (1.2, dict(key=0x301)), (1.3, {}), (1.4, dict(knob=2, steps=-3, number=1)), (1.5, dict(knob=1, steps=5, number=2)),
          (1.6, dict(knob=4, steps=9, number=3)), (1.7, dict(key=0x303, number=3)), (2.9, dict(number=3)), (3.1, dict(key=0x30B, number=3)), (3.3, None),
          (3.6, dict(number=3)), (3.7, dict(key=0x30F, number=3)), (3.8, dict(number=3))]          # a touch on the first key of the bottom row, FUNC, MOX, TUNE, knobs, NB for 1.2 s, BAND and the PC dies with it down; then FUNC again,
#           on the menu line FIRMWARE UPDATE, which must do nothing
def said(t):
    if not a.remote: return bytes(16)
    s = [q for k, q in SCRIPT if k <= t][-1]; return bytes(16) if s is None else remote.message(**s)
img = open(a.image, "rb").read(); RELAY = len(img) > os.path.getsize("upstream/build/FT-710_DISPLAY_V0108.bin")
FR = {}
SDMAP = bytes((i * 167 + (i >> 8)) & 255 for i in range(0x20000)); STATUS = open("out/display/status.bin", "rb").read(); assert len(STATUS) == 151
b = Radio(img, a.seed, (0x2097F000, 0x20980000), 50000)
b.pc, b.done, b.trace, b.stop = E.BANK + 0x2C, 0, collections.Counter(), None; b.uc.reg_write(A.UC_ARM_REG_CPSR, 0x193)      # FIQ unmasked: with it masked the kernel never switches tasks from an interrupt
b.run(a.boot * 1000000)
if b.stop: raise SystemExit("boot stopped: %s" % b.stop)
print("booted, kernel tasks %d; SCIF5 receive interrupt %s" % (sum(bytes(b.uc.mem_read(0x208DBBA0 + 4 * k, 4)) != b"\0\0\0\0" for k in range(64)), "on" if RXI in b.enabled else "off"), "priorities", {i: b.prio.get(i, 0) >> 3 for i in (RXI, SDR_DONE, PC_DONE, SDR_SS, TICK, MS)}, flush=True)
b.attach(); b.last_ack = 0.; b.go(a.seconds); wire = b"".join(b.wire); open(a.out, "wb").write(wire)
print("%.2f s simulated in %.0f s; %s" % (b.t, b.wall, b.boot_error or "no crash"))
print("MAIN link:", {k: v for k, v in b.n.items() if k != "ev"}, "| last ACK at %.2f s; overruns cleared by the relay %d; reception %s" % (b.last_ack, b.cleared, "STOPPED" if b.orer else "alive"))
print("stack of the PC link task: %d bytes below its waiting point" % (b.top - b.low))
w = sorted(x * 1e6 for x in b.wait); print("FPGA link ready again after a frame: median %.0f us, 99 %% %.0f, worst %s" % (w[len(w) // 2], w[len(w) * 99 // 100], " ".join("%.0f" % x for x in w[-6:])))
print("longest time in interrupts %.0f us; FPGA frames lost %d of %d (%.1f %%)" % (b.worst * 1e6, len(b.lost), b.frame, 100 * len(b.lost) / b.frame) + ("; frames lost after each cut: %s" % [sum(c <= t < c + .19 for _, t in b.lost) for c in [a.cut[0] + .2 * i for i in range(int((a.seconds - a.cut[0]) / .2))]] if a.cut else ""))
u = stream.Units(); units = u.feed(wire + bytes(4096)); n = collections.Counter(k for k, _ in units); print("to the PC: %s; worst wait %d FF bytes; not recognised %d bytes" % (dict(n), b.worst_ff, max(0, u.junk - 5000)))
got = [f for k, f in units if k == "fpga"]; where = {f: k for k, f in FR.items()}; seq = [where.get(f, -1) for f in got]; gaps = [y - x - 1 for x, y in zip(seq, seq[1:]) if y != x + 1]
st = [f for k, f in units if k == "status"]; print("FPGA frames at the PC: %d, unknown %d, jumps %d %s; status blocks %.0f/s, S-meter values seen %d, diag %s" % (len(got), seq.count(-1), len(gaps), gaps[:8], len(st) / b.t, len({f[4 + 94] for f in st} | {f[2916 + 94] for k, f in units if k == "block"}), struct.unpack("<7I", st[-1][164:192]) if st else "-"))
seen = [v for i, (k, v) in enumerate(b.panel) if i and v != b.panel[i - 1][1]]; good = {f[:850] for f in FR.values()}
print("panel: %.1f new traces/s, %d of %d whole; SD cluster map intact: %s; units sent to the PC: %s" % (len(seen) / b.t, sum(v in good for v in seen), len(seen), bytes(b.uc.mem_read(0x605C0C60, 0x20000)) == SDMAP, sorted({"%X+%d" % x for x in b.sent if x[1] != 6800}) + ["%d groups" % sum(x[1] == 6800 for x in b.sent)]))
if a.remote:
    c = [x for i, x in enumerate(b.calls) if not i or x[1:] != b.calls[i - 1][1:]]; m = bytes(v for _, v in b.to_main); print("remote: calls", [" ".join(["%.2f" % x[0], x[1], *("%X" % v if x[1] == "key" else str(v) for v in x[2:])]) for x in c])
    print("remote: frames to MAIN", [m[i:i + n].hex(" ") for i in range(len(m)) for n in (6, 7) if m[i] == 0xE0 + (n == 7) and len(m) >= i + n and sum(m[i:i + n - 1]) & 255 == m[i + n - 1]])
