"""The bridge for SDR programs, asked as SDR++ asks a Hermes-Lite 2, over the network, with a make-believe radio behind it."""
import os, sys, time; os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import socket, struct, threading; import numpy as np, viewer as V, bridge
from fractions import Fraction
from PySide6.QtTest import QTest
# the resampler alone: a tone comes out at its frequency, in pieces of any size, and nothing else does
for fs, rate in ((312500, 192000), (312500, 384000), (156250, 96000), (78125, 48000)):
    f = .37 * min(rate, .9 * fs); z = np.exp(2j * np.pi * f / fs * np.arange(120000)).astype(np.complex64); r = bridge.Resampler(Fraction(fs), rate); y = []; i = 0; rng = np.random.default_rng(2)
    while i < len(z): k = int(rng.integers(1, 9000)); y.append(r.feed(z[i:i + k])); i += k
    y = np.concatenate(y)[2000:]; n = np.arange(len(y)); c = np.vdot(np.exp(2j * np.pi * f / rate * n), y) / len(y); left = 10 * np.log10(np.mean(abs(y - c * np.exp(2j * np.pi * f / rate * n)) ** 2)); assert abs(abs(c) - 1) < .01 and left < -80 and abs(len(y) + 2000 - 120000 * rate / fs) < 200, (fs, rate, abs(c), left)
app = V.QApplication([]); sys.setswitchinterval(.001); sys.argv = ["viewer"]; probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); probe.bind(("", 0)); port = probe.getsockname()[1]; probe.close(); bridge.Bridge.__init__.__defaults__ = (port,)
RADIO = r"""import re, sys, threading; sys.path.insert(0, %r); import viewer as V; r = V.Sim(False); r.sig = [x for x in r.sig if x[0] in (7040050, 7075300, 7141900, 7215000)]
def hear():
    while b := sys.stdin.buffer.read1(999): r.send("".join(re.findall("[A-Z]{2}[0-9A-Z]*;", b.decode("latin-1"))))      # the messages for the display come here too
threading.Thread(target=hear, daemon=True).start(); r.run(lambda b: (sys.stdout.buffer.write(b), sys.stdout.flush()))""" % os.path.dirname(os.path.abspath(__file__))
import tempfile; path = tempfile.mkdtemp() + "/radio.py"; open(path, "w").write(RADIO); r = V.Sim(False)      # as a process, like the real one; r obeys the same commands here, to look at
class Cat:
    def send(self, s): w.child.stdin.write(s.encode()); w.child.stdin.flush(); r.send(s)
    def ask(self, q): r.obey(); return r.ask(q)
w = V.Main(type("A", (), dict(file=None, sim=False, iq=False, cat="/none", view_only=False, record=None, bytes=1e6, reader=path, lib="", bridge=True))()); w.cat = Cat(); w.resize(1200, 700); w.show(); QTest.qWait(1500)
class Program:
    """What SDR++ does (source_modules/hermes_source)."""
    def __init__(self): self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 22); self.s.settimeout(.2); self.to = ("127.0.0.1", port); self.n = 0; self.got = []; self.on = True; threading.Thread(target=self.hear, daemon=True).start()
    def raw(self, b): self.s.sendto(b, self.to)
    def reg(self, a, v): self.raw(struct.pack(">HBBI", 0xEFFE, 1, 2, self.n) + b"\x7F\x7F\x7F" + struct.pack(">BI", a << 1, v) + bytes(504) + bytes(512)); self.n += 1
    def start(self, on=True): [self.raw(b"\xEF\xFE\x04" + bytes((0x81 if on else 0,)) + bytes(60)) for _ in range(5)]
    def hear(self):
        while self.on:
            try: b = self.s.recv(2048); self.got.append((time.monotonic(), b))
            except socket.timeout: pass
            except OSError: return
    def iq(self, t, n=1):
        """t seconds of what comes: samples of each receiver, packets lost, samples per second."""
        self.got.clear(); QTest.qWait(int(t * 1000)); r.obey(); g = [(a, b) for a, b in self.got if b[2] == 1]; assert g, "nothing comes"; seq = [struct.unpack(">I", b[4:8])[0] for _, b in g]; per = 504 // (6 * n + 2)
        assert all(len(b) == 1032 and b[:4] == b"\xEF\xFE\x01\x06" and b[8:11] == b[520:523] == b"\x7F\x7F\x7F" for _, b in g); d = np.frombuffer(b"".join(b[16:16 + per * (6 * n + 2)] + b[528:528 + per * (6 * n + 2)] for _, b in g), np.uint8).reshape(-1, 6 * n + 2)[:, :6 * n].reshape(-1, n, 2, 3).astype(np.int32)
        v = ((d[..., 0] << 24 | d[..., 1] << 16 | d[..., 2] << 8) >> 8) / 2. ** 24; return (v[..., 1] + 1j * v[..., 0]).T, seq[-1] - seq[0] + 1 - len(seq), len(d) / (g[-1][0] - g[0][0])      # SDR++: "IQ swapped for some reason"
def peak(z, rate, f0, near):
    """The strongest signal within 700 Hz of a frequency, and how far above the noise."""
    n = 1 << 15; s = abs(np.fft.fftshift(np.fft.fft(z[-n:] * np.blackman(n)))) ** 2; f = f0 + (np.arange(n) - n // 2) * rate / n; k = abs(f - near) < 700; i = np.flatnonzero(k)[np.argmax(s[k])]; return f[i], 10 * np.log10(s[i] / np.median(s))
p = Program(); p.raw(b"\xEF\xFE\x02" + bytes(61)); QTest.qWait(300); a = p.got[0][1]; assert len(a) == 60 and a[:3] == b"\xEF\xFE\x02" and a[3:9] == bridge.MAC and a[10] == 6 and not w.hires.isChecked()
dial = r.freq; assert w.link.isChecked(); w.link.setChecked(False); p.start(); p.reg(0, 2 << 24); p.reg(1, 7150000); QTest.qWait(2500); z, lost, speed = p.iq(1.5); f, db = peak(z[0], 192000, 7150000, 7141900); assert w.hires.isChecked() and r.span == 200000 and abs(r.centre() - 7150000) <= 10, (r.span, r.centre())
assert not lost and abs(speed - 192000) < 9000 and abs(f - 7141900) < 10 and db > 30, (lost, speed, f, db); f, db = peak(z[0], 192000, 7150000, 7215000); assert abs(f - 7215000) < 10 and db > 30, (f, db); print("192 kHz: %.0f samples/s, %d packets lost" % (speed, lost))
w.v.set_view(7600000, 20000); QTest.qWait(700); r.obey(); assert abs(r.centre() - 7150000) <= 10 and r.freq == dial, "looking elsewhere in the viewer does not take the band away from the program"
for i, rate in enumerate(bridge.RATES):                      # at 384 kHz it is this Python that may not read 3,000 packets a second in time
    p.reg(0, i << 24); p.reg(1, 7030000); QTest.qWait(1500); z, lost, speed = p.iq(1.2); f, db = peak(z[0], rate, 7030000, 7040050); assert lost <= (0, 0, 0, 60)[i] and abs(speed - rate) < .1 * rate and abs(f - 7040050) < 10 and db > 25 and r.span == (50000, 100000, 200000, 200000)[i], (rate, lost, speed, f, db, r.span)
p.reg(0, 1 << 24 | 1 << 3 | 4); p.reg(1, 1); p.reg(2, 7074000); p.reg(3, 7145000); QTest.qWait(1500); z, lost, speed = p.iq(1.2, 2); a, b = peak(z[0], 96000, 7074000, 7075300), peak(z[1], 96000, 7145000, 7141900); assert not lost and abs(a[0] - 7075300) < 10 and abs(b[0] - 7141900) < 10 and min(a[1], b[1]) > 25 and r.freq == dial, (a, b, r.freq); print("two receivers: %.0f and %.0f" % (a[0], b[0]))
p.got.clear(); p.raw(struct.pack(">HBBI", 0xEFFE, 1, 2, 0) + b"\x7F\x7F\x7F" + struct.pack(">BI", 0x80 | 0x3D << 1 | 1, 0x07AC8C00) + bytes(1016)); QTest.qWait(200); assert any(b[11] == 0x80 | 0x3D << 1 and b[12:16] == b"\x07\xAC\x8C\x00" or b[523] == 0x80 | 0x3D << 1 for _, b in p.got if b[2] == 1), "a question gets its answer"; assert not any("TX" in c or "MX" in c for c in r.got), "never transmits"
p.reg(0, 0); p.reg(1, 7141900); level = []
for g in (12, 32): p.reg(10, 64 | g); QTest.qWait(1200); level.append(10 * np.log10(np.mean(abs(p.iq(.6)[0]) ** 2)))
assert abs(level[1] - level[0] - 20) < 1, ("the gain of the program", level); q = Program(); q.start(); QTest.qWait(300); assert not [1 for _, b in q.got if b[2] == 1], "one program at a time"; q.s.close()
p.reg(0, 2 << 24); p.reg(1, 14100000); QTest.qWait(1500); r.obey(); assert abs(r.freq - 14100000) < 10 and abs(r.centre() - 14100000) <= 10, ("another band: the dial goes too", r.freq)
w.link.setChecked(True); QTest.qWait(400); assert r.freq == 14100000
def dial(f, t=700): p.reg(1, f); QTest.qWait(t); r.obey(); return r.freq
c = w.v.frame.centre; p.reg(0, 2 << 24 | 4); p.reg(2, 14100000); QTest.qWait(300); assert dial(14125500) == 14125500 and abs(r.centre() - 14100000) <= 10, ("its dial, not the middle of its window", r.freq, r.centre())
n = len(r.got); [(p.reg(1, 14125500 + 10 * i), QTest.qWait(3)) for i in range(1, 101)]; assert dial(14126510) == 14126510 and 2 < sum(x[:2] == "FA" for x in r.got[n:]) < 25, ("a turn of the wheel does not flood the radio", r.freq, w.program, r.got[n:])
p.reg(2, 7100000); assert dial(7074000, 1500) == 7074000 and abs(r.centre() - 7100000) <= 10, ("another band", r.freq, r.centre())
w.link.setChecked(False); assert dial(7090000) == 7074000, "not linked"; w.link.setChecked(True); QTest.qWait(300); r.obey(); assert r.freq == 7090000, "on linking it goes to where the program is"
w.v.frame.tx = True; w.turn(7095000); assert w.turned[0] == 7090000, "not while transmitting"; w.v.frame.tx = False
p.start(False); QTest.qWait(400); r.send("FA007144000;"); QTest.qWait(400); p.start(); p.reg(0, 2 << 24 | 4); p.reg(2, 7100000); assert dial(7100000, 1200) == 7144000, "does not move when it connects"
p.reg(0, 2 << 24); assert dial(14100000, 1500) == 14100000
# with a program that has TCI, as Station Master Pro speaks it: its echoes come late, and its window does not say where it is tuned
import tci, queue; ear = socket.create_server(("127.0.0.1", 0)); said = []; box = queue.Queue()
def program():
    c, _ = ear.accept(); f = c.makefile("rb"); box.put(c)
    while f.readline().strip(): pass
    say = lambda m: c.sendall(bytes((0x81, len(m))) + m); c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n"); say(b"vfo:0,0,7100000;modulation:0,am;"); say(b"modulations_list:LSB,USB,CW,CWR,AM,SAM,FM,DIGL,DIGU;"); c.sendall(b"\x82\x03abc"); say(b"READY;"); program.say = say
    while len(h := f.read(2)) == 2: k = f.read(4); m = bytes(x ^ k[i & 3] for i, x in enumerate(f.read(h[1] & 127))); said.append(m.decode()); threading.Timer(.4, say, (m,)).start()
threading.Thread(target=program, daemon=True).start(); tci.PORTS = (ear.getsockname()[1],); QTest.qWait(2500); r.obey(); assert w.tied and r.freq == 14100000 and r.voice == 9 and said == ["vfo:0,0,14100000;", "modulation:0,digu;"], ("the program goes to the radio", said, r.freq)
program.say(b"vfo:0,0,7049651;"); QTest.qWait(900); r.obey(); assert r.freq == 7049650 and len(said) == 2, ("the radio goes to the program", r.freq, said)
for i in range(1, 9): w.send("FA%09d;" % (7049650 + 100 * i)); QTest.qWait(60)                    # the knob of the radio
QTest.qWait(1200); r.obey(); assert r.freq == 7050450 and said[-1] == "vfo:0,0,7050450;" and len(said) > 2, ("the program goes to the radio, and its late echoes do not pull back", r.freq, said)
# the mode: the program's reaches the radio and is not sent back; the radio's reaches the program, and its late echoes do not undo a second change
mode = lambda: V.MODES[r.voice]; n = len(said)
for word, name in (("lsb", "LSB"), ("usb", "USB"), ("cw", "CW-U"), ("cwr", "CW-L"), ("am", "AM"), ("sam", "AM"), ("fm", "FM"), ("digl", "DATA-L"), ("digu", "DATA-U"), ("wfm", "DATA-U")): program.say(b"modulation:0,%s;" % word.encode()); QTest.qWait(400); r.obey(); assert mode() == name and len(said) == n, (word, mode(), said[n:])
for k, word in (("2", "usb"), ("3", "cw"), ("7", "cwr"), ("6", "digl")): w.send("MD0%s;" % k); QTest.qWait(250); assert said[-1] == "modulation:0,%s;" % word, (k, said[n:])
QTest.qWait(1200); r.obey(); assert mode() == "RTTY-L" and len(said) == n + 4, ("late echoes", mode(), said[n:])
w.send("MD0D;"); QTest.qWait(3500); program.say(b"modulation:0,am;"); QTest.qWait(300); r.obey(); assert mode() == "AM-N" and said[-1] == "modulation:0,am;", "narrow AM is AM for the program: it stays"
w.v.frame.tx = True; w.hear_mode("lsb"); r.obey(); QTest.qWait(300); r.obey(); assert mode() == "AM-N", "not while transmitting"
n = len(said); assert dial(7060000) == 7050450 and len(said) == n, "with TCI, what counts is what it says there"; w.link.setChecked(False); QTest.qWait(300); assert not w.tied; w.send("FA007055000;MD01;"); QTest.qWait(400); assert len(said) == n; w.link.setChecked(True); box.get().close(); QTest.qWait(300)
tci.PORTS = (); w.send("FA014100000;"); p.reg(1, 14100000); QTest.qWait(1200); r.obey(); assert r.freq == 14100000
n0 = w.bridge.put; w.bridge.put = lambda f, c, d: n0(f, 0, d); QTest.qWait(300); z, lost, speed = p.iq(.8); assert not z.any() and abs(speed - 192000) < 25000, 'silence while the radio transmits, but it goes on'; w.bridge.put = n0
p.start(False); QTest.qWait(300); p.got.clear(); QTest.qWait(300); assert not p.got and not w.wide; p.start(); p.reg(1, 14100000); QTest.qWait(500); assert p.got; p.on = False; p.s.close(); QTest.qWait(1200); assert not w.bridge.on and not w.wide, "a program that closes without saying so"
w.share.setChecked(False); w.share.setChecked(True); QTest.qWait(200); assert w.bridge; w.close(); print("bridge correct"); sys.stdout.flush(); os._exit(0)
