"""Test of the I/Q at each width, on the radio. With --write it WRITES register 0x2E of the FPGA and the span (SS05), and ALWAYS gives both back on leaving.
Without --write it only looks. It never transmits; it refuses to start if the radio is transmitting or is not in normal mode.
It stops early if the S-meter stays still for 1.5 s, CAT fails twice in a row or frames stop coming: that is how the one power-off we had began (docs/log.md).
    test_widths.py [--write] [--plan "50:7801:5 100:7801:5 200:3801:5"] [--save PREFIX] [--video FILE.mkv] [--lib libft4222.so] [--display 0193]     plan: kHz, value of register 0x2E, seconds"""
import atexit, argparse, collections, glob, os, select, signal, struct, subprocess, sys, termios, threading, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../viewer")); import stream, numpy as np
KHZ = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000]; RATE = {1: 125e6 / 76800, 2: 125e6 / 38400, 5: 125e6 / 19200, 10: 125e6 / 9600, 20: 125e6 / 4800, 50: 125e6 / 1600, 100: 125e6 / 800, 200: 125e6 / 400, 500: 125e6 / 150, 1000: 125e6 / 100}
p = argparse.ArgumentParser(); p.add_argument("--write", action="store_true"); p.add_argument("--plan", default="50:7801:5 100:7801:5 200:3801:5 1000:3801:5"); p.add_argument("--save"); p.add_argument("--video"); p.add_argument("--lib", default=""); p.add_argument("--display", default="0193"); a = p.parse_args()
plan = [(int(k), int(c, 16), float(s)) for k, c, s in (x.split(":") for x in a.plan.split())]; assert all(k in KHZ and c & ~0x7C00 == 1 and s <= 120 for k, c, s in plan), "plan"
def bail(*_): raise SystemExit("signal")
for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT): signal.signal(s, bail)
fd = os.open(glob.glob("/dev/serial/by-id/*CP2105*if00*")[0], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK); t = termios.tcgetattr(fd)
t[0] = t[1] = t[3] = 0; t[2] = termios.CS8 | termios.CREAD | termios.CLOCAL; t[4] = t[5] = termios.B38400; termios.tcsetattr(fd, termios.TCSANOW, t); lock = threading.Lock()
def ask(q):
    with lock:
        while select.select([fd], [], [], .02)[0]: os.read(fd, 999)
        os.write(fd, q.encode()); b = b""; e = time.monotonic() + .7
        while time.monotonic() < e and not b.endswith(b";"):
            if select.select([fd], [], [], .05)[0]: b += os.read(fd, 99)
        return b.decode(errors="replace")
def put(q, check, want, tries=5):
    for _ in range(tries):
        with lock: os.write(fd, q.encode())
        time.sleep(.3); r = ask(check)
        if r == want: break
    return r
class Reader:
    """USB reader, running all the time; run() looks at a stretch."""
    def __init__(self):
        self.c = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../viewer/reader.py"), a.lib], stdout=subprocess.PIPE); self.u = stream.Units()
    def run(self, sec, khz=None, keep=None, guard=False):
        lat = []; stop = threading.Event()
        def cat():
            while not stop.wait(.5): t = time.monotonic(); r = ask("FA;"); lat.append((time.monotonic() - t) * 1000 if len(r) == 12 else None)
        th = threading.Thread(target=cat); th.start(); n = collections.Counter(); x = stream.Samples(); sm = None; moves = 0; tr = None; traces = sides = 0; side = None; diag = []; why = None; ns = runs = same = 0; longest = cur = 0; nb = 0; fill, junk, slips = self.u.fill, self.u.junk, self.u.slips; end = b""; t0 = tsm = tf = time.monotonic()
        try:
            while time.monotonic() - t0 < sec and not why:
                if not select.select([self.c.stdout], [], [], 2)[0]: why = "nothing comes over USB"; break
                b = self.c.stdout.read(16384); now = time.monotonic(); nb += len(b)
                if not b: why = "the reader ended"; break
                if keep: keep.write(b)
                for kind, f in self.u.feed(b):
                    n[kind] += 1; tr2 = None
                    if kind == "fpga":
                        tf = now; r, tr2 = x.feed(f)
                        for z, new in r:
                            if new: runs += 1; cur = 0
                            cur += len(z); longest = max(longest, cur); ns += len(z); same += int((z[1:].real == z[:-1].real).sum())
                    else:
                        s = f[4:155] if kind == "status" else f[2916:3067]
                        if s[94] != sm: sm = s[94]; tsm = now; moves += 1
                        if kind == "status": diag.append(struct.unpack("<7I", f[164:192]))
                        else: tr2 = f[:850]
                    if tr2 is not None and tr2 != tr: tr = tr2; traces += 1; q = tr[:100] + tr[750:]; sides += q != side; side = q
                if guard and now - tsm > 1.5: why = "the S-meter has been still for 1.5 s"
                if guard and lat[-2:] == [None, None]: why = "CAT does not answer"
                if khz and now - tf > 1 and now - t0 > 1.5: why = "no I/Q comes"
        finally: stop.set(); th.join()
        dt = time.monotonic() - t0; ok = [v for v in lat if v is not None]
        if why: print("   STOPPED after %.1f s: %s" % (dt, why))
        print("   %.1f s, %.2f Mbit/s: %s; filler %d bytes, not recognised %d, bit slips %d; Yaesu traces %.1f/s, sides change %.1f/s" % (dt, nb * 8e-6 / dt, dict(n), self.u.fill - fill, self.u.junk - junk, self.u.slips - slips, traces / dt, sides / dt))
        if n["fpga"]:
            print("   FPGA frames lost: %d of %d (%.2f %%), bad headers %d; %d-bit samples, link %s" % (x.lost, x.lost + n["fpga"], 100 * x.lost / (x.lost + n["fpga"]), x.bad, 16 if x.wide else 8, "fast" if x.turbo else "slow"))
            if khz: print("   %.0f samples/s of %.0f (%.1f %%); %d runs, the longest of %d samples; equal to the previous one %.1f %%" % (ns / dt, RATE[khz], 100 * ns / dt / RATE[khz], runs, longest, 100 * same / max(ns, 1)))
        if len(diag) > 1: print("   DISPLAY says: PC too slow %d, serial overruns %d, interrupts crossed %d, nothing ready %d, unknown frames %d, frames %d, SPI errors %d" % tuple((y - z) & 0xFFFFFFFF for y, z in zip(diag[-1], diag[0])))
        print("   CAT: %d answers, %d missing, %.0f ms at most; the S-meter moved %d times" % (len(ok), len(lat) - len(ok), max(ok or [0]), moves - 1)); return moves - 1, why
s0 = {k: ask(k) for k in "VE1; VE2; TX; FA; MD0; SS05; SS06; SPSR002E;".split()}; print("before:", s0)
if s0["TX;"] != "TX0;" or s0["SPSR002E;"] != "SPSR0001;" or s0["VE1;"] != "VE1%s;" % a.display: raise SystemExit("the radio is not in the state expected: nothing written")
R = Reader(); atexit.register(R.c.terminate); print("watching"); m, why = R.run(4)
if m < 8 or why:
    print("the S-meter does not move (no antenna?): it could not be used to stop in time")
    if a.write: raise SystemExit("nothing written")
v = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "quiet", "-y", "-f", "v4l2", "-input_format", "mjpeg", "-video_size", "1920x1080", "-framerate", "30", "-i", "/dev/video0", "-c", "copy", a.video], stdin=subprocess.PIPE) if a.video else None
if v: atexit.register(lambda: v.communicate(b"q")); time.sleep(3)
try:
    for khz, code, sec in plan if a.write else []:
        ss = "SS05%d0000;" % KHZ.index(khz); print("== %d kHz, register %04X:" % (khz, code), put(ss, "SS05;", ss), put("SPSW002E%04X;" % code, "SPSR002E;", "SPSR%04X;" % code)); R.run(.5)
        f = open("%s_%d_%04X.bin" % (a.save, khz, code), "wb") if a.save else None; _, why = R.run(sec, khz, f, True)
        if why: break
finally:
    if a.write: put("SPSW002E0801;", "SPSR002E;", "SPSR0801;"); print("register given back:", put("SPSW002E0001;", "SPSR002E;", "SPSR0001;"), "| span given back:", put(s0["SS05;"], "SS05;", s0["SS05;"]))
print("back to normal"); R.run(6); s1 = {k: ask(k) for k in s0}; print("state as before" if s1 == s0 else "changed: %s" % {k: (s0[k], s1[k]) for k in s0 if s0[k] != s1[k]})
