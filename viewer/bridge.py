"""The radio for SDR programs, over the network. It answers like a Hermes-Lite 2 (openHPSDR protocol 1, UDP 1024), which SDR++, SDR Console, Quisk, SparkSDR and many more already know:
they find "a Hermes-Lite 2" and get 48, 96, 192 or 384 kHz of I/Q with 24 bits. The radio gives 200 kHz without gaps: 192 covers it, and at 384 the edges are empty.

Receive only: the MOX bit and the transmit samples are thrown away. A program chooses the centre and the width; the viewer moves the window of the radio's scope there, and what is
still missing is shifted here, so the frequencies are right at every moment. Up to four receivers, each with its frequency, as long as the radio's window has them.
Protocol: https://github.com/softerhardware/Hermes-Lite2/wiki/Protocol

It runs as a process of its own (Bridge starts it), so that nothing the window does can delay a packet. In: records of a centre, a divisor and a frame of the FPGA. Out: what the program wants, a line each."""
import collections, errno, os, socket, struct, subprocess, sys, threading, time
from fractions import Fraction
import numpy as np, stream
RATES = (48000, 96000, 192000, 384000); PORT = 1024; MAC = bytes((2, 0xF7, 0x10, 0, 0, 1)); VERSION = 74; RECEIVERS = 4; BLOCK = 5000; LAP = 1250      # every rate of the radio and of the programs is a whole number of 625ths of the other

GONE = (errno.ECONNREFUSED, errno.ECONNRESET)          # nobody listens there any more

class Resampler:
    """From fs to rate, both exact, without losing the phase between calls: overlapping blocks of 5,000 samples through an FFT, cut or padded there. Kaiser window, 90 dB, flat to 0.49 of the slower one."""
    def __init__(self, fs, rate):
        r = Fraction(rate) / Fraction(fs) * BLOCK; assert r.denominator == 1; self.n = r.numerator; w = min(BLOCK, self.n); fc = min(self.n / BLOCK, 1) / 2 * .985; t = np.arange(LAP + 1) - LAP / 2; h = 2 * fc * np.sinc(2 * fc * t) * np.kaiser(LAP + 1, 9)
        self.k = np.arange(w) - w // 2; self.h = np.fft.fft(h / h.sum(), BLOCK)[self.k].astype(np.complex64) * (self.n / BLOCK); self.skip = LAP * self.n // BLOCK; self.buf = np.zeros(LAP, np.complex64)
    def feed(self, x):
        x = np.concatenate((self.buf, x)); out = [np.empty(0, np.complex64)]; at = 0
        while len(x) - at >= BLOCK: y = np.zeros(self.n, np.complex64); y[self.k] = np.fft.fft(x[at:at + BLOCK])[self.k] * self.h; out.append(np.fft.ifft(y)[self.skip:].astype(np.complex64)); at += BLOCK - LAP
        self.buf = x[at:]; return np.concatenate(out)

class Receiver:
    def __init__(self): self.f = 0; self.key = None; self.turn = 0.
    def feed(self, z, fs, centre, rate):
        if (fs, rate) != self.key: self.key = (fs, rate); self.r = Resampler(fs, rate)
        d = (self.f - centre) / float(fs)
        if abs(d) > .5 + rate / 2 / float(fs): z = np.zeros_like(z)                    # nothing of what it asks for is in the radio's window
        elif d: z = (z * np.exp(-2j * np.pi * (self.turn + d * np.arange(len(z))))).astype(np.complex64)
        self.turn = (self.turn + d * len(z)) % 1; return self.r.feed(z)

class Hermes:
    def __init__(self, wish, port=PORT):
        """wish(frequency, rate, dial): a program wants that, and is tuned to dial; wish(0, 0, 0): it has gone."""
        self.wish = wish; self.sock = s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1 << 20)
        if sys.platform == "linux": s.setsockopt(socket.IPPROTO_IP, 11, 1)      # IP_RECVERR, which socket names only since Python 3.14: so that we know when a program closes without saying so
        s.bind(("", port)); s.settimeout(.5); self.client = None; self.alive = True; self.reset(); self.q = collections.deque(maxlen=2000); self.new = threading.Event(); self.lock = threading.Lock()
        for f in (self.listen, self.work): threading.Thread(target=f, daemon=True).start()
    def reset(self): self.rate = 48000; self.n = 1; self.duplex = False; self.watchdog = True; self.dial = 0; self.rx = [Receiver() for _ in range(RECEIVERS)]; self.out = np.empty((RECEIVERS, 0), np.complex64); self.seq = self.turn = 0; self.answers = collections.deque(maxlen=32); self.asked = None; self.gain = 20
    # ---- from the program
    def listen(self):
        while self.alive:
            try: b, who = self.sock.recvfrom(2048)
            except socket.timeout: b = b""
            except OSError as e:
                if not self.alive: return
                if e.errno in GONE: self.stop()
                time.sleep(.01); continue
            if self.client and self.watchdog and time.monotonic() - self.last > 5: self.stop()      # it has died
            if len(b) < 4 or b[:2] != b"\xEF\xFE": continue
            if b[2] == 2: self.sock.sendto((b"\xEF\xFE" + bytes((3 if self.client else 2,)) + MAC + bytes((VERSION, 6)) + bytes(8) + bytes((RECEIVERS, 0x45, 0))).ljust(60, b"\0"), who)
            elif b[2] == 4 and b[3] & 1:
                if self.client and self.client != who: continue                                     # one program at a time, as the real one
                with self.lock:
                    if not self.client: self.q.clear()
                    self.watchdog = not b[3] & 128; self.last = time.monotonic(); self.client = who
                self.tell()
            elif b[2] == 4 and who == self.client: self.stop()
            elif b[2] == 1 and len(b) >= 1032 and who[0] == (self.client or who)[0]:
                self.last = time.monotonic()
                for at in (8, 520):
                    if b[at:at + 3] == b"\x7F\x7F\x7F": self.obey(b[at + 3], struct.unpack(">I", b[at + 4:at + 8])[0])
                self.tell()
    def obey(self, c0, v):
        a = c0 >> 1 & 63
        if c0 & 128: self.answers.append((a, v))
        if a == 0:
            self.duplex = bool(v & 4); rate, n = RATES[v >> 24 & 3], min((v >> 3 & 15) + 1, RECEIVERS)
            if (rate, n) != (self.rate, self.n):
                with self.lock: self.rate, self.n = rate, n; self.out = np.empty((RECEIVERS, 0), np.complex64)
        elif a == 1 and v:                                      # where it would transmit: its dial, wherever the receivers are
            self.dial = v
            if not self.duplex: self.rx[0].f = v
        elif a == 10: self.gain = (v & 63) - 12 if v & 64 else 20 - (v & 31 if v & 32 else 0)      # dB, as the real one; here it is only a multiplication, before the 24 bits
        elif 2 <= a < 2 + RECEIVERS and v: self.rx[a - 2].f = v
    def tell(self):
        """What the radio should receive: every receiver, if they fit in what it can give; otherwise the first."""
        if not self.client or not self.rx[0].f: return
        f = [r.f for r in self.rx[:self.n] if r.f]; lo, hi = min(f), max(f); w = self.rate + hi - lo; ask = ((lo + hi) // 2, w) if w <= 275000 else (f[0], self.rate); ask += (self.dial or f[0],)
        if ask != self.asked: self.asked = ask; self.wish(*ask)
    def stop(self):
        with self.lock: had = self.client; self.client = None; f = [r.f for r in self.rx]; self.reset()
        for r, x in zip(self.rx, f): r.f = x                    # some programs give the frequency once, before starting again
        if had: self.wish(0, 0, 0)
    # ---- to the program
    def put(self, frame, now):
        """A frame of the FPGA, and the (centre in Hz, exact samples per second) it was taken with, or None while it transmits."""
        if self.client: self.q.append((frame, now)); self.new.set()
    def work(self):
        x = stream.Samples(); was = None; quiet = 0
        while self.alive:
            self.new.wait(.5); self.new.clear()
            while self.q:
                frame, now = self.q.popleft(); wide = x.wide; runs, _ = x.feed(frame)
                if now and now != was or wide != x.wide: was = now or was; quiet = time.monotonic() + .08      # samples of the new window come before we are told
                if not runs or not was: continue
                z = np.concatenate([r for r, _ in runs])
                if not now or time.monotonic() < quiet: z = np.zeros_like(z)      # silence, not a stop: some programs give up without data
                with self.lock:
                    if self.client and self.rx[0].f: self.send(z, *was)
    def send(self, z, centre, fs):
        y = [r.feed(z, fs, centre, self.rate) for r in self.rx[:self.n]]; k = min(map(len, y)); self.out = np.concatenate((self.out[:self.n], np.stack([v[:k] for v in y])), 1); per = 504 // (6 * self.n + 2); m = self.out.shape[1] // (2 * per)
        if not m: return
        s = self.out[:, :m * 2 * per].T; self.out = self.out[:, m * 2 * per:]; v = np.empty((len(s), self.n, 2), np.int32); g = 8388607.; s = s * (g * 10 ** (self.gain / 20)); v[:, :, 0] = np.clip(s.imag, -g, g); v[:, :, 1] = np.clip(s.real, -g, g)      # Q goes first, as in the real one
        rows = np.zeros((len(s), 6 * self.n + 2), np.uint8); rows[:, :6 * self.n] = v.astype(">i4").view(np.uint8).reshape(len(s), 2 * self.n, 4)[:, :, 1:].reshape(len(s), -1); d = rows.reshape(m, 2, -1)
        for i in range(m):
            p = struct.pack(">HBBI", 0xEFFE, 1, 6, self.seq)
            for j in (0, 1): p += b"\x7F\x7F\x7F" + self.status() + d[i, j].tobytes().ljust(504, b"\0")
            self.seq = self.seq + 1 & 0xFFFFFFFF
            try: self.sock.sendto(p, self.client)
            except OSError as e:
                if e.errno in GONE: self.watchdog = True; self.last = 0      # listen() closes it
                return
    def status(self):
        if self.answers: a, v = self.answers.popleft(); return struct.pack(">BI", 128 | a << 1, v)
        self.turn = (self.turn + 1) % 3; return struct.pack(">BI", self.turn << 3, VERSION if self.turn == 0 else 0)      # address 0, bit 25 at 0: transmit inhibited

RECORD = struct.Struct("<qi"); SIZE = RECORD.size + 1700
class Bridge:
    """The process, seen from the viewer. wish(frequency, rate, dial) as in Hermes; wish(-1, 0, 0) if it could not start."""
    def __init__(self, wish, port=PORT):
        self.p = subprocess.Popen([sys.executable, os.path.abspath(__file__), str(port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE); self.wish = wish; self.on = False; self.q = collections.deque(maxlen=200); self.new = threading.Event()
        for f in (self.hear, self.push): threading.Thread(target=f, daemon=True).start()
    def hear(self):
        for l in self.p.stdout: f, r, d = map(int, l.split()); self.on = f > 0; self.wish(f, r, d)
    def put(self, frames, centre, divisor):
        """Frames of the FPGA; the I/Q is 125 MHz / divisor. centre 0: do not use them (the radio is transmitting)."""
        if self.on and frames: h = RECORD.pack(centre, divisor); self.q.append(b"".join(h + f for f in frames)); self.new.set()
    def push(self):
        while self.p.poll() is None:
            self.new.wait(1); self.new.clear()
            try:
                while self.q: self.p.stdin.write(self.q.popleft())
                self.p.stdin.flush()
            except (OSError, ValueError): return
    def close(self): self.wish = lambda *_: None; self.p.terminate(); self.p.wait(2)

def main(port):
    def wish(*a): print(*a, flush=True)
    try: h = Hermes(wish, port)
    except OSError as e: print("The bridge for SDR programs cannot use UDP port %d: %s" % (port, e), file=sys.stderr); wish(-1, 0, 0); return
    while len(b := sys.stdin.buffer.read(SIZE)) == SIZE: c, d = RECORD.unpack_from(b); h.put(b[RECORD.size:], (c, Fraction(125000000, d)) if c else None)

if __name__ == "__main__": main(int(sys.argv[1]) if len(sys.argv) > 1 else PORT)
