"""Read only: versions and state by CAT, and what comes over USB for some seconds. It writes nothing to the radio.   usage: check.py [SECONDS] [libft4222.so]"""
import collections, glob, os, select, subprocess, sys, termios, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../viewer")); import stream
fd = os.open(sorted(glob.glob("/dev/serial/by-id/*CP2105*if00*"))[0], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK); a = termios.tcgetattr(fd)      # never if01: there RTS/DTR are PTT and key
a[0] = a[1] = a[3] = 0; a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL; a[4] = a[5] = termios.B38400; termios.tcsetattr(fd, termios.TCSANOW, a)
def ask(q):
    while select.select([fd], [], [], .02)[0]: os.read(fd, 999)
    os.write(fd, q.encode()); b = b""; e = time.monotonic() + .7
    while time.monotonic() < e and not b.endswith(b";"):
        if select.select([fd], [], [], .05)[0]: b += os.read(fd, 99)
    return b.decode(errors="replace")
KEYS = {"VE0;": "MAIN", "VE1;": "DISPLAY", "VE2;": "IFDSP", "VE3;": "SDR", "FA;": "VFO-A", "TX;": "transmitting", "SS05;": "scope span", "SS06;": "scope mode", "SPSR002E;": "stream register"}; s0 = {k: ask(k) for k in KEYS}
for k, v in s0.items(): print("%-16s %-10s %s" % (KEYS[k], k, v or "no answer"))
sec = float(sys.argv[1]) if len(sys.argv) > 1 else 10; p = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(stream.__file__), "reader.py"), *sys.argv[2:3]], stdout=subprocess.PIPE); u = stream.Units(); n = collections.Counter(); traces = set(); total = 0; t0 = None
while (t0 is None or time.monotonic() - t0 < sec) and (b := p.stdout.read(16384)):
    t0 = t0 or time.monotonic(); total += len(b)
    for kind, d in u.feed(b): n[kind] += 1; kind == "block" and traces.add(d[:850])
p.terminate(); p.wait(5); dt = time.monotonic() - t0 if t0 else 1
print("USB: %.2f Mbit/s, %s, %.1f new scope traces/s; %d filler bytes, %d not recognised, %d bit slips" % (total * 8e-6 / dt, dict(n) or "nothing", len(traces) / dt, u.fill, u.junk, u.slips)); s1 = {k: ask(k) for k in KEYS if k != "FA;"}; print("state unchanged" if all(s0[k] == v for k, v in s1.items()) else "state changed: %s" % s1)
