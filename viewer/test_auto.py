"""The viewer's automatic mode against a make-believe radio that takes time to obey: wherever you look, the radio ends up covering it, with few commands and without touching the tuning.
With a folder as argument it leaves a picture of each case there."""
import os, sys, time; os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import viewer as V
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
app = V.QApplication([]); sys.setswitchinterval(.001); out = sys.argv[1] if len(sys.argv) > 1 else None; sys.argv = ["viewer"]; shots = 0
def window(iq, size=(1600, 900)):
    w = V.Main(type("A", (), dict(file=None, sim=True, iq=iq, cat=None, view_only=False, record=None, bytes=1e6, reader="", lib=""))()); w.resize(*size); w.show(); wait(w, lambda: w.v.frame and not w.first); QTest.qWait(600); return w
def wait(w, f, t=6):
    e = time.monotonic() + t
    while not f(): assert time.monotonic() < e, ("timeout", w.stat.text(), w.goal, w.sim and w.sim.got[-6:]); QTest.qWait(20)
def covered(w):
    """With what the radio really does, not with what the viewer believes."""
    r = w.sim; h = w.half(r.span); c = r.centre(); lo, hi = w.v.fc - w.v.width_hz / 2, w.v.fc + w.v.width_hz / 2; tol = .004 * w.v.width_hz + 21; return (abs(c - w.v.fc) <= 30 and r.span == w.v.width_hz if w.v.width_hz in V.SPANS else c - h <= lo + tol and hi - tol <= c + h) and not w.goal and not w.zoomed.isActive()
def shot(w, name):
    global shots; shots += 1
    if out: QTest.qWait(1200); os.makedirs(out, exist_ok=True); w.grab().save("%s/%02d_%s.png" % (out, shots, name))
def wheel(w, f, n, pause=30):
    for _ in range(abs(n)): p = QPointF(w.v.f_to_x(f), 300); w.v.wheelEvent(QWheelEvent(p, p, QPoint(), QPoint(0, 120 if n > 0 else -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)); QTest.qWait(pause)
for iq in (False, True):
    w = window(iq); r = w.sim; assert w.v.width_hz == r.span and w.v.fc == r.centre(), "on opening, the radio's window"
    if not iq: r.freq += 200000; wait(w, lambda: w.v.fc == r.centre()); r.freq -= 200000; wait(w, lambda: w.v.fc == r.centre()); r.cursor = 7125000; wait(w, lambda: w.v.fc == r.centre()); assert not r.got, "until the view is touched, the radio decides"
    assert not r.got or r.got == ["SPSW002E2001"], r.got; dial = r.freq; before = (r.layout, r.span); r.got.clear()
    if iq: w.hires.setChecked(True); QTest.qWait(900); r.got.clear()
    slow = []; expect = {}
    for width in (1000, 3000, 10000, 20000, 50000, 65000, 100000, 130000, 190000, 260000, 480000, 700000, 1000000):      # widths and places
        for where in (7141900, 7030000, 7230000, 7600000):
            r.got.clear(); t = time.monotonic(); w.v.set_view(max(where, 6500000 + width / 2), width); wait(w, lambda: covered(w)); took = time.monotonic() - t; slow.append(took); n = len({c for c in r.got if c[:2] in ("FD", "SS")}); assert n <= 3 and r.freq == dial and abs(w.v.width_hz - width) < 1, (width, where, r.got)
        expect[width] = r.span; shot(w, "%s_%dk" % ("iq" if iq else "yaesu", width / 1000))
    print("high resolution:" if iq else "Yaesu's trace:", "52 views covered, in %.2f s (median), %.2f at most; span chosen" % (sorted(slow)[26], max(slow)), {a // 1000: b // 1000 for a, b in expect.items()})
    assert all(b == (a if a in V.SPANS else next(s for s in V.SPANS if 2 * w.half(s) >= a * .999)) for a, b in expect.items())
    r.got.clear(); w.v.set_view(7141900, 60000); wait(w, lambda: covered(w)); r.got.clear(); w.v.set_view(7142100, 58000); QTest.qWait(500); assert not [c for c in r.got if c[:4] != "SPSW"], r.got      # what is already received costs no commands; the register of the span before may still be on its way
    w.v.set_view(7141900, 200000); wait(w, lambda: covered(w)); QTest.qWait(300); r.got.clear(); f0 = 7142600; wheel(w, f0, 14); x = w.v.f_to_x(f0); wait(w, lambda: covered(w)); n = [c for c in r.got if c[:5] == "FD002"]; assert len(n) <= 3 and abs(w.v.x_to_f(x) - f0) < 2, (n, x); assert w.v.width_hz == 1000; wheel(w, f0, -14); assert w.v.width_hz == 1000000; wait(w, lambda: covered(w)); print("  wheel: 14 notches, %d moves of the window" % len(n)); 
    w.v.set_view(7141900, 100000); wait(w, lambda: covered(w)); QTest.qWait(300); r.got.clear(); a = QPoint(1500, 500); QTest.mousePress(w.v, Qt.LeftButton, pos=a)      # a long drag of 4 s
    shut = total = 0
    for k in range(130): QTest.mouseMove(w.v, a - QPoint(10 * k, 0)); QTest.qWait(30); h = w.half(r.span); c = r.centre(); total += 1; shut += w.v.fc + w.v.width_hz / 2 > c + h + 500 or w.v.fc - w.v.width_hz / 2 < c - h - 500
    QTest.mouseRelease(w.v, Qt.LeftButton, pos=a - QPoint(1290, 0)); wait(w, lambda: covered(w)); n = [c for c in r.got if c[:5] == "FD002"]; print("  drag of %.0f kHz: %d moves of the window, something not covered %.0f %% of the time" % ((w.v.fc - 7141900) / 1e3, len(n), 100 * shut / total)); assert len(n) <= 10 and r.freq == dial and not [c for c in r.got if c[:2] == "FA"]
    f = w.v.fc; r.got.clear(); p = QPointF(800, w.v.spec_h() + 8)
    for _ in range(20): w.v.wheelEvent(QWheelEvent(p, p, QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)); QTest.qWait(40)
    wait(w, lambda: covered(w) and not w.lead); assert abs(w.v.fc - f - 2 * w.v.width_hz) < 50, "wheel on the scale"; print("  wheel on the scale, two screens: %d moves" % sum(c[:5] == "FD002" for c in r.got))
    r.got.clear(); w.v.set_view(7141900, 20000); wait(w, lambda: covered(w)); w.v.set_view(7146000, 4000); QTest.qWait(500); r.freq += 10; QTest.qWait(400); at = w.v.fc
    assert abs(at - r.freq) < 5, "when the dial leaves the view, the view goes after it"
    fc = w.v.fc; r.freq += 700; QTest.qWait(400); assert w.v.fc == fc, "inside the view it does not move"
    for f in (14195000, 3650000, 14200000): r.freq = f; wait(w, lambda: covered(w) and abs(w.v.fc - f) < 5)                       # band change
    w.set_span(100000); wait(w, lambda: covered(w)); assert w.v.width_hz == 100000 and w.v.fc == 14200000; shot(w, "band")
    w.v.set_view(14800000, 1000000); wait(w, lambda: covered(w)); w.tune(15100000); wait(w, lambda: w.v.frame.freq == 15100000 and covered(w)); assert w.v.fc == 14800000      # the dial goes to another band without leaving the view
    r.deaf = True; w.v.set_view(14900000, 1000000); wait(w, lambda: w.stuck); r.deaf = False
    w.tune(14200000); wait(w, lambda: w.v.frame.freq == 14200000 and not w.stuck and covered(w)); w.v.set_view(14200000, 100000); wait(w, lambda: covered(w))
    w.v.set_view(14290000, 9000); w.home(); assert w.v.fc == 14200000; w.home(); wait(w, lambda: covered(w))
    for k in range(8): bad = bytearray(151); bad[16] = [5 | 1 << 6, 3 | 2 << 6, 15, 0][k % 4]; bad[116:120] = (7000000 + 999983 * k).to_bytes(4, "big"); b = bytearray(1184); b[4:155] = bad; w.q.append(("status", bytes(b))); QTest.qWait(120)
    assert w.auto.isChecked() and w.v.fc == 14200000, "a single damaged status does not count"
    r.todo.append((0, "SS058")); r.got.clear(); wait(w, lambda: r.span == w.v.width_hz == V.SPANS[8]); QTest.qWait(500); assert abs(w.v.fc - r.centre()) <= 30 and w.auto.isChecked() and not [c for c in r.got if c[:2] in ("FD", "SS")], (w.v.width_hz, r.got)      # span changed on the radio
    r.freq = dial; wait(w, lambda: covered(w)); w.close(); time.sleep(.3); r.obey(); assert (r.layout, r.span) == before and r.fix[7] == 7000000 and not r.iq, (r.layout, r.span, r.fix, r.iq); print("  on closing, mode, span and FIX start as they were")
w = window(False); r = w.sim; r.deaf = True; w.v.set_view(7600000, 20000); wait(w, lambda: w.stuck); a, b = w.reach(); assert a <= w.v.fc <= b; r.got.clear(); w.v.set_view(7600000, 20000); QTest.qWait(500); assert w.v.fc <= b and not r.got; print("radio that does not answer: it stays inside what it receives"); w.close()
w = window(False); r = w.sim; ask = r.ask; w.v.set_view(7600000, 20000); r.send = lambda s: r.got.append(s); wait(w, lambda: w.stuck, 9); assert len([c for c in r.got if "FD002" in c]) == 4; print("radio that does not obey: 4 tries and it stops"); w.cat = None; w.close()
w = window(False); r = w.sim; w.v.set_view(7141900, 20000); wait(w, lambda: covered(w)); QTest.qWait(200); r.todo.append((0, "SS0640000")); wait(w, lambda: not w.auto.isChecked()); r.got.clear(); w.v.set_view(7600000, 5000); QTest.qWait(500); assert not r.got and w.reach()[0] <= w.v.fc <= w.reach()[1]; print("mode changed on the radio: the radio decides"); w.close(); assert r.layout == "4"
w = window(False); r = w.sim; w.auto.setChecked(False); QTest.qWait(100); r.got.clear(); w.v.set_view(7900000, 5000000); assert w.v.width_hz == r.span and not r.got; w.set_span(20000); wait(w, lambda: r.span == 20000 and w.v.width_hz <= 20000); assert w.reach()[0] <= w.v.fc <= w.reach()[1]; print("without automatic: the view stays inside what is received"); w.close()
print("automatic mode correct"); sys.stdout.flush(); os._exit(0)
