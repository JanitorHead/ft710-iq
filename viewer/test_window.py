"""The viewer's window without a radio: the reader fails at first (radio off) and then gives frames; the CAT port is a simulated one.

Checks the warning, that it recovers by itself, that a click tunes once, that dragging and the double click write nothing, that --view-only does not write and that
"High resolution" turns itself off if no I/Q comes, stays on if it does and is turned off on closing."""
import os, pty, sys, tempfile, time; os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); V = __import__("viewer"); import stream, numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
d = tempfile.mkdtemp(); tool = d + "/reader.py"; g = V.Sim(True); z = np.exp(2j * np.pi * .1 * np.arange(376 * 256)) * .3; open(d + "/iq.bin", "wb").write(b"".join(g.frame(z[376 * k:376 * k + 376], True) for k in range(256)))
whole = np.frombuffer(open(d + "/iq.bin", "rb").read() * 2, np.uint8); cut = lambda k: whole[1700 * k + 1234:1700 * k + 1234 + 1701].astype(int)      # DISPLAY out of step: each piece starts in the middle of a frame and some bits off
open(d + "/split.bin", "wb").write(b"".join(((cut(k)[:-1] << k % 7 + 1 | cut(k)[1:] >> 7 - k % 7) & 255).astype(np.uint8).tobytes() for k in range(256)))
open(tool, "w").write('''import os, sys, time
class Cable:
    """Plays the cable: the radio off, in normal mode, or with I/Q if it is "modified"."""
    def __init__(self):
        if not os.path.exists(%r): raise SystemExit("FT_OpenEx failed (status 2)")
        self.b = b""; self.k = 0; self.iq = open(%r, "rb").read()
    def takes(self): return b"RC01" if os.path.exists(%r) else bytes(4)
    def read(self, n):
        while len(self.b) < n:
            s = bytearray(151); s[16] = 5; s[44] = 1; s[116:120] = s[124:128] = (14100000).to_bytes(4, "big"); s[94] = self.k & 255; self.k += 1; time.sleep(.016)
            if os.path.exists(%r): i = self.k %% 64 * 4 * 1700; self.b += (open(%r, "rb").read() if os.path.exists(%r) else self.iq)[i:i + 6800] + bytes(4) + bytes(s) + bytes(5) + b"IQ30" + bytes(28) + self.takes() + bytes(972) + b"\\xff\\1\\xee\\1" * 4
            else: self.b += os.urandom(850) + bytes(2066) + bytes(s) + bytes(37) + self.takes() + bytes(972) + b"\\xff\\1\\xee\\1" * 4
        r, self.b = self.b[:n], self.b[n:]; return r
c = Cable()
try:
    while True: sys.stdout.buffer.write(c.read(16384)); sys.stdout.buffer.flush()
except BrokenPipeError: os._exit(0)
''' % (d + "/on", d + "/iq.bin", d + "/v13", d + "/modified", d + "/split.bin", d + "/broken"))
app = V.QApplication([]); m, s = pty.openpty(); os.set_blocking(m, False)
def sent():
    try: return os.read(m, 999).decode()
    except BlockingIOError: return ""
def until(f, t=8):
    e = time.monotonic() + t
    while not f(): assert time.monotonic() < e, "timeout"; QTest.qWait(50)
def window(*extra):
    sys.argv = ["viewer"]; p = dict(file=None, sim=False, iq=False, cat=os.ttyname(s), view_only=False, record=None, bytes=1e6, reader=tool, lib="x"); p.update(extra)
    w = V.Main(type("A", (), p)()); w.resize(1200, 700); w.auto.setChecked(False); w.show(); return w
for only in (False, True):
    if os.path.exists(d + "/on"): os.remove(d + "/on")
    w = window(("view_only", only)); until(lambda: "No scope data" in w.stat.text()); open(d + "/on", "w").close(); until(lambda: "frames/s" in w.stat.text() and w.v.frame); assert sent() == ""
    at = QPoint(int(w.v.f_to_x(14110000)), 300); wait = V.QApplication.doubleClickInterval() + 200
    QTest.mouseDClick(w.v, Qt.LeftButton, pos=at); QTest.qWait(wait); assert sent() == "", "the double click has written"
    QTest.mouseClick(w.v, Qt.LeftButton, pos=at); QTest.mouseDClick(w.v, Qt.LeftButton, pos=at); QTest.qWait(wait); assert sent() == "", "the double click has written"
    QTest.mousePress(w.v, Qt.LeftButton, pos=at); QTest.mouseMove(w.v, at + QPoint(90, 0)); QTest.mouseRelease(w.v, Qt.LeftButton, pos=at + QPoint(90, 0)); QTest.qWait(wait); assert sent() == "", "dragging has written"
    w.home(); at = QPoint(round(w.v.f_to_x(14110000)), 300); QTest.mouseClick(w.v, Qt.LeftButton, pos=at); QTest.qWait(wait); got = sent()
    assert (got == "") if only else (got.startswith("FA") and got.endswith(";") and len(got) == 12 and abs(int(got[2:11]) - 14110000) <= 50), got
    w.hires.setChecked(True); until(lambda: not w.hires.isChecked()); got2 = sent(); assert not got2 if only else got2.startswith("SPSW002E6001;") and got2.endswith("SPSW002E0001;") and set(got2.split(";")) == {"SPSW002E6001", "SPSW002E0001", ""}, got2
    if not only:
        open(d + "/modified", "w").close(); w.hires.setChecked(True); QTest.qWait(5000); assert w.hires.isChecked() and w.sp.x.wide and "continuous I/Q, 16 bits" in w.stat.text() and sent() == "SPSW002E6001;", w.stat.text()
    if not only:                                            # split frames: it turns the mode off and on again by itself
        fixes = w.fixes; open(d + "/broken", "w").close(); t0 = time.monotonic(); got3 = [""]; until(lambda: got3.append(got3[-1] + sent()) or "SPSW002E0001;SPSW002E6001;" in got3[-1], 4); os.remove(d + "/broken"); print("split frames: realigned in %.1f s" % (time.monotonic() - t0)); QTest.qWait(2500); assert w.hires.isChecked() and not sent() and "continuous I/Q" in w.stat.text() and w.fixes == fixes + 1, (fixes, w.fixes, w.stat.text())
    child = w.child; os.path.exists(d + "/modified") and os.remove(d + "/modified"); w.close(); assert sent().replace("SPSW002E2001;SPSW002E0001;", "") == ("" if only else "SPSW002E0001;" * 2); os.path.exists(d + "/modified") and os.remove(d + "/modified"); until(lambda: child.poll() is not None); print("view only:" if only else "normal:", "click ->", got or "nothing")
open(d + "/v13", "w").close(); w = window(); until(lambda: w.said and w.v.frame); sent(); open(d + "/modified", "w").close(); w.hires.setChecked(True); QTest.qWait(1500); assert w.hires.isChecked() and sent() == "SPSW002E7801;"
w.hires.setChecked(False); os.remove(d + "/modified"); QTest.qWait(400); assert sent() == "SPSW002E0801;SPSW002E0001;"; open(d + "/modified", "w").close(); w.hires.setChecked(True); QTest.qWait(800); assert sent() == "SPSW002E7801;"; os.remove(d + "/modified"); w.close(); assert sent().startswith("SPSW002E0801;SPSW002E0001;")
print("window correct"); sys.stdout.flush(); os._exit(0)
