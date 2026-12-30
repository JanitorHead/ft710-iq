"""The panel window: what each click, key and turn makes the radio receive. No radio needed."""
import os, struct, sys, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import panel, remote
app = QApplication([]); got = []; p = panel.Panel(panel.Hand(lambda m: got.append((time.monotonic(), m)))); p.resize(840, 700); p.show(); QTest.qWait(50)
def read(m):
    s, a, b, c = struct.unpack("<4s3I", m); h = 0x811C9DC5          # as remote.c does it
    for w in (a, b, c & 255): h = (h ^ w) * 0x01000193 % 2 ** 32; h ^= h >> 15
    assert s == b"R710" and h & 0xFFFFFF == c >> 8 and len(m) == 16; return (a & 0xFFFF, a >> 16 & 0x7FFF, a >> 31, b & 0xFFFF, b >> 16 & 255, (b >> 24 ^ 128) - 128, c & 255)
def take(): QTest.qWait(500); r = [read(m) for _, m in got]; t = [x for x, _ in got]; assert all(b - a > .07 for a, b in zip(t, t[1:])), "a state too short for the radio"; got.clear(); return r
s = p.screen; b = s.box(); pt = lambda x, y: QPoint(round(b.x() + (x + .5) * b.width() / 800), round(b.y() + (y + .5) * b.height() / 480))
def wheel(w, n): QApplication.sendEvent(w, QWheelEvent(QPointF(5, 5), QPointF(w.mapToGlobal(QPoint(5, 5))), QPoint(), QPoint(0, 120 * n), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False))
near = lambda q, x, y: abs(q[0] - x) < 2 and abs(q[1] - y) < 2
QTest.mouseClick(s, Qt.LeftButton, pos=pt(66, 450)); r = take(); assert len(r) == 2 and near(r[0], 66, 450) and r[0][2] == 1 and r[1][2:4] == (0, 0), r
QTest.mousePress(s, Qt.LeftButton, pos=pt(100, 300)); [QTest.mouseMove(s, pt(100 + 10 * i, 300)) for i in range(30)]; QTest.mouseRelease(s, Qt.LeftButton, pos=pt(390, 300)); r = take(); assert near(r[-2], 390, 300) and r[-1][2] == 0 and len(r) <= 4, r
QTest.mouseClick(p.keys["FUNC"], Qt.LeftButton); r = take(); assert [q[3] for q in r] == [0x30F, 0], r
wheel(s, 1); wheel(s, 1); wheel(s, -5); r = take(); n = {q[6]: q[4:6] for q in r}; assert sum(v[1] for v in n.values()) == -3 and all(v[0] == remote.FUNC for v in n.values()), r
QTest.mousePress(p.keys["NB"], Qt.LeftButton); QTest.qWait(120); p.hide(); r = take(); assert r[-1][2:4] == (0, 0), r
# the CAT port for other programs
import catport, tempfile, termios; path = tempfile.mkdtemp() + "/cat"; radio = []; can = [True]; c = catport.Port(path, radio.append, p.hand.order, lambda: can[0]); f = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
def say(s, wait=.4):
    os.write(f, s.encode()); QTest.qWait(int(wait * 1000))
    try: return os.read(f, 999).decode()
    except BlockingIOError: return ""
assert say("FA;MD0;XT1;XT") == "" and radio == ["FA;", "MD0;", "XT1;"]; assert say(";") == "" and radio[3:] == ["XT;"]; c.answer(b"FA007100000;"); assert say("XR;") == "FA007100000;XR1;"; got.clear()
assert say("XP066450;XKBAND;XN2-03;", .8) == ""; r = take(); assert [q[:4] for q in r[:4]] == [(66, 450, 1, 0), (0, 0, 0, 0), (0, 0, 0, 0x30B), (0, 0, 0, 0)] and r[-1][4:6] == (2, -3), r
t0 = time.monotonic(); say("xhnb;XL400300;XU;", 2.8); t = [round(b - a, 1) for (a, _), (b, _) in zip(got, got[1:])]; r = take(); assert [q[:4] for q in r] == [(0, 0, 0, 0x303), (0, 0, 0, 0), (400, 300, 1, 0), (0, 0, 0, 0), (0, 0, 0, 0)] and t[0] == t[2] == 1.2, (r, t)
for wrong in ("XP800000;", "XP000480;", "XP1;", "XKMOX;", "XKTUNE;", "XKPTT;", "XN4+01;", "XN1+100;", "XZ;", "X;"): assert say(wrong, .1) == "?;", wrong
can[0] = False; assert say("XR;XP100100;", .2) == "XR0;?;" and not take(); assert len(radio) == 4; c.close(); assert not os.path.lexists(path); os.close(f)
assert not {0x300, 0x301, 0x302, 0x340} & set(remote.KEYS.values())
print("panel correct")
