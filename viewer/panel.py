"""The radio's screen, keys and knobs in a window (display/remote.c in the radio). The picture comes over the same USB cable (display/screen.c), or from a capture card on the
radio's DVI socket.
Click = finger on the screen; wheel = FUNC knob. The radio does not accept TUNE, MOX or PTT from here, but its screen can play a voice or CW memory, which transmits."""
import collections, glob, subprocess, threading, time
from PySide6.QtCore import QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QComboBox, QGridLayout, QLabel, QPushButton, QVBoxLayout, QWidget
import remote, screen

HOLD = .08            # s that each state lasts at least: the radio looks every 10 ms and wants it twice, and one read of the USB bridge takes 20
ROWS = (("FUNC", "BAND", "MODE", "QMB", "AB", "VM", "MV", "SPLIT"), ("DSP", "STEP", "FINE", "NAR", "NB", "DNR", "CLAR", "ZIN"))
NAMES = dict(AB="A/B", VM="V/M", MV="M▸V", ZIN="ZIN/SPOT", STEP="STEP/MCH", FINE="FINE/FAST")
ZONES = [(0, 10, 280, 80, "meter"), (282, 10, 96, 50, "VFO A"), (382, 10, 104, 50, ""), (491, 10, 152, 50, "frequency"), (648, 10, 152, 50, ""), (443, 109, 356, 69, "filter"), *((1 + 110 * i, 109, 110, 79, n) for i, n in enumerate(("ATT", "IPO", "DNF", "AGC"))), (4, 205, 792, 195, "scope"), *((133 * i, 420, 133, 60, "key %d" % (i + 1)) for i in range(6))]      # drawn when there is no picture

class Hand:
    """What is being pressed. put() queues states; the timer hands them over one by one, each long enough to be seen."""
    def __init__(self, send): self.send = send; self.q = collections.deque(); self.now = {}; self.number = 0; self.t = 0.; self.least = HOLD; self.look = None; self.told = 0; self.timer = QTimer(); self.timer.timeout.connect(self.step); self.timer.start(10)       # look: a function that says what to ask of display/screen.c
    def put(self, **k):
        if self.q and self.q[-1].get("down") and k.get("down") and "hold" not in self.q[-1]: self.q[-1] = k      # the finger moves: only the last place matters
        else: self.q.append(k)
    def turn(self, knob, steps):
        if self.q and self.q[-1].get("knob") == knob and abs(self.q[-1]["steps"] + steps) < 100: self.q[-1]["steps"] += steps; return
        self.number = self.number + 1 & 255; self.put(**{**{k: v for k, v in (self.q[-1] if self.q else self.now).items() if k in ("x", "y", "down", "key")}, "knob": knob, "steps": steps, "number": self.number})
    def order(self, states):
        """From catport.py: states with their "hold", the seconds each must last."""
        for s in states: self.turn(s["knob"], s["steps"]) if "knob" in s else self.q.append(dict(s))
    def step(self):
        if self.q and time.monotonic() - self.t >= self.least: k = self.q.popleft(); self.least = k.pop("hold", HOLD); self.now = {"number": self.number, **k}; self.t = time.monotonic(); self.say()
        elif (self.look() if self.look else 0) != self.told: self.say()
    def say(self): self.told = self.look() if self.look else 0; self.send(remote.message(**{"number": self.number, **self.now}, look=self.told))
    def let_go(self): self.q.clear(); self.least = HOLD; self.now = {}; self.say()

class Screen(QWidget):
    picture = Signal(object)
    def __init__(self, hand): super().__init__(); self.hand = hand; self.im = None; self.finger = False; self.proc = None; self.radio = None; self.turned = 0; self.setMinimumSize(400, 240); self.picture.connect(self.show_picture)
    def sizeHint(self): return self.minimumSize() * 2
    def box(self): w = min(self.width(), self.height() * 5 // 3); h = w * 3 // 5; return QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h)
    def at(self, p): b = self.box(); return min(max(int((p.x() - b.x()) * 800 / b.width()), 0), 799), min(max(int((p.y() - b.y()) * 480 / b.height()), 0), 479)
    def show_picture(self, im): self.im = im; self.update()
    def source(self, dev):
        """dev: "usb", /dev/videoN or empty."""
        p, self.proc = self.proc, None; self.im = self.radio = None; self.update()
        if p: p.kill(); p.wait()
        if dev == "usb": self.radio = screen.Screen(); return
        if not dev: return
        p = self.proc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg", "-i", dev, "-vf", "fps=15,scale=800:480", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
        def run():
            while len(b := p.stdout.read(800 * 480 * 3)) == 800 * 480 * 3 and self.proc is p: self.picture.emit(QImage(b, 800, 480, 2400, QImage.Format_RGB888).copy())
        threading.Thread(target=run, daemon=True).start()
    def paintEvent(self, _):
        p = QPainter(self); b = self.box(); p.fillRect(self.rect(), QColor("#05070c"))
        if self.im: p.setRenderHint(QPainter.SmoothPixmapTransform); p.drawImage(b, self.im); return
        k = b.width() / 800; p.setPen(QColor("#5b6b85")); p.drawRect(b.adjusted(0, 0, -1, -1))
        for x, y, w, h, n in ZONES: r = QRect(int(b.x() + x * k), int(b.y() + y * k), int(w * k), int(h * k)); p.drawRect(r); p.drawText(r, Qt.AlignCenter, n)
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton: self.finger = True; x, y = self.at(e.position()); self.hand.put(x=x, y=y, down=1)
    def mouseMoveEvent(self, e):
        if self.finger: x, y = self.at(e.position()); self.hand.put(x=x, y=y, down=1)
    def mouseReleaseEvent(self, e):
        if self.finger and e.button() == Qt.LeftButton: self.finger = False; self.hand.put()
    def wheelEvent(self, e):
        self.turned += e.angleDelta().y(); n = int(self.turned / 120); self.turned -= n * 120
        if n: self.hand.turn(remote.FUNC, n)

class Knob(QLabel):
    def __init__(self, text, n, hand): super().__init__(text); self.n, self.hand, self.turned = n, hand, 0; self.setObjectName("knob"); self.setAlignment(Qt.AlignCenter); self.setToolTip("Turn it with the wheel")
    def wheelEvent(self, e):
        self.turned += e.angleDelta().y(); n = int(self.turned / 120); self.turned -= n * 120
        if n: self.hand.turn(self.n, n)

class Panel(QWidget):
    def __init__(self, hand, settings=None):
        super().__init__(); self.setObjectName("panel"); self.setAttribute(Qt.WA_StyledBackground); self.setWindowTitle("FT-710 screen"); self.hand = hand; self.can = None; self.screen = Screen(self.hand); self.settings = settings; self.keys = {}
        v = QVBoxLayout(self); v.addWidget(self.screen, 1); g = QGridLayout(); v.addLayout(g)
        for i, row in enumerate(ROWS):
            for j, n in enumerate(row):
                b = self.keys[n] = QPushButton(NAMES.get(n, n)); b.setFocusPolicy(Qt.NoFocus); b.pressed.connect(lambda n=n: self.hand.put(key=remote.KEYS[n])); b.released.connect(self.hand.put); g.addWidget(b, i, j)
        for j, (n, k) in enumerate((("DIAL  ⟳", remote.DIAL), ("FUNC  ⟳", remote.FUNC), ("STEP  ⟳", remote.STEP))): g.addWidget(Knob(n, k, self.hand), 2, 2 * j, 1, 2)
        self.pick = QComboBox(); self.pick.addItem("Picture by USB", "usb"); self.pick.addItem("No picture", ""); self.pick.setToolTip("By USB from the radio itself, or from a capture card connected to its EXT-DISPLAY socket"); self.pick.setFocusPolicy(Qt.NoFocus)
        for d in sorted(glob.glob("/dev/video*")): self.pick.addItem(d, d)
        self.pick.currentIndexChanged.connect(self.choose); g.addWidget(self.pick, 2, 6, 1, 2); self.note = QLabel(); v.addWidget(self.note); self.able(None)
    def choose(self, _=0):
        self.screen.source(self.pick.currentData() if self.isVisible() else ""); self.ask()
        if self.settings and self.isVisible(): self.settings.setValue("screen", self.pick.currentData())
    def able(self, can):
        """What the radio says that it does: 0 nothing, 1 takes orders, 2 also sends its screen; None: not known yet."""
        self.can = can; self.ask(); self.note.setText({2: "", 1: "" if self.pick.currentData() != "usb" else "This display firmware does not send its screen in the way this viewer reads: it needs display 01-9A", None: "Waiting for the radio", 0: "This display firmware does not take orders from the PC: it needs display/remote.c"}[can]); self.note.setVisible(bool(self.note.text()))
    def ask(self): self.hand.look = self.screen.radio.look if self.screen.radio and self.can == 2 else None       # older ones would take it for a finger out of the screen
    def packet(self, kind, b):
        """Something of the screen has come from the radio."""
        if s := self.screen.radio: s.feed(kind, b)
    def refresh(self):
        s = self.screen.radio
        if s and s.new: s.new = False; self.screen.show_picture(screen.picture(s.im))
    def showEvent(self, _):
        i = self.pick.findData(self.settings.value("screen", "usb")) if self.settings else 0
        self.pick.blockSignals(True); self.pick.setCurrentIndex(max(i, 0)); self.pick.blockSignals(False); self.choose()
    def hideEvent(self, _): self.screen.source(""); self.ask(); self.hand.let_go()
