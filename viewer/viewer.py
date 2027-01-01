#!/usr/bin/env python3
"""Spectrum and waterfall of the Yaesu FT-710 on the PC, over the USB cable the radio already has.

    viewer.py                         the radio (only one program at a time can read the scope: close SCU-LAN10 software, wfview...)
    viewer.py --sim [--iq]            a synthetic band, no radio
    viewer.py --file radio.bin        play a --record recording
    viewer.py --record radio.bin      also save what the radio sends, as it comes
    viewer.py --view-only             never opens the CAT port: nothing you do changes the radio
    viewer.py --cat /dev/serial/...   another CAT port (default: the first CP2105, "if00")
    viewer.py --lib libft4222.so      FTDI's library (default: the one inside the "ft4222" package from PyPI)

The stock radio sends blocks of 4,096 bytes: 0..849 scope trace (850 points, inverted: 0 = maximum; 425 is the centre and the span covers 791),
2916..3066 status, trailer FF 01 EE 01. With the modified firmware and "High resolution" it sends FPGA frames of I/Q and short status blocks instead (stream.py).

Mouse: wheel = next or previous span of the radio (with Ctrl, free zoom; on the frequency scale or with Shift, pan), drag = pan, click = tune, double click = back to the dial; drag the frequency scale = more or less waterfall.
Keys: P peaks, M average, R clear history, F full screen, space pause, 1..0 show 1 kHz to 1 MHz, + and - zoom, arrows pan.
"Automatic": the radio follows what you look at. The viewer picks its span and puts the scope window there (FIX mode, SS06, with the start in FD002: the tuning is not touched), only when
what it receives does not cover the view. If the view is as wide as one of the radio's spans, both show the same window, from the same frequency to the same frequency. On closing or turning it off, the mode, span and start go back to what they were. Without it the view stays inside what the radio receives.
"High resolution" asks the modified FPGA for I/Q with register 0x2E (bit 13 on, 12 fast link, 14 samples of 16 bits), which Yaesu does not use and which is cleared at power-off.
Up to 50 kHz, continuous, 16 bits; 100 kHz, continuous, 8 bits; 200 kHz to 1 MHz, in bursts. If nothing comes in 5 s it turns itself off and says so. Closing the viewer turns it off too.
"""
import argparse, collections, functools, glob, json, os, select, signal, subprocess, sys, termios, threading, time
import numpy as np, shiboken6, bridge, catport, panel, tci
from PySide6.QtCore import QPointF, QRect, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLabel, QGridLayout, QMainWindow, QMenu, QSlider, QToolBar, QToolButton, QWidget, QWidgetAction
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import stream

POINTS = 791
SPANS = [1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000, 1000000]
IQ_RATE = {1000: 125e6 / 76800, 2000: 125e6 / 38400, 5000: 125e6 / 19200, 10000: 125e6 / 9600, 20000: 125e6 / 4800, 50000: 125e6 / 1600,
           100000: 125e6 / 800, 200000: 125e6 / 400, 500000: 125e6 / 150, 1000000: 125e6 / 100}
FLAT = .44               # with I/Q the band is flat up to here (fraction of the sample rate): 37 % wider than the span. Measured on the radio
MODES = ["LSB", "USB", "CW-L", "CW-U", "AM", "AM-N", "FM", "FM-N", "DATA-L", "DATA-U", "DATA-FM", "D-FM-N", "RTTY-L", "RTTY-U", "PSK"]
CAT_PORT = "/dev/serial/by-id/usb-Silicon_Labs_CP2105_*-if00-port0"      # never if01: there RTS/DTR are PTT and key
AXIS = 24                # height of the frequency scale, between spectrum and waterfall
POWER = 10. ** (np.arange(256) / 20)       # half dB to power
STYLE = """* { color: #c9d4e5; font-size: 12px } QMainWindow, QToolBar, QStatusBar { background: #0e1420; border: 0 } QToolBar { padding: 5px 8px; spacing: 7px; border-bottom: 1px solid #1c2637 }
QLabel#dial { color: #ffffff; font: bold 21px monospace; padding-right: 4px } QLabel#dial[tx="true"] { color: #ff5c5c } QLabel#mode { color: #6fc3ff; font: bold 13px; padding-right: 12px } QLabel#name { color: #7f8ea6; padding-left: 8px }
QCheckBox { background: #182132; border: 1px solid #26334a; border-radius: 11px; padding: 4px 11px } QCheckBox:hover { border-color: #3f76a8 } QCheckBox:checked { background: #14507f; border-color: #3fa9ff; color: #ffffff } QCheckBox { spacing: 0 } QCheckBox::indicator { width: 0; height: 0; border: 0; background: transparent; image: none }
QToolButton { background: #182132; border: 1px solid #26334a; border-radius: 5px; padding: 4px 10px } QToolButton:hover { border-color: #3f76a8 } QToolButton::menu-indicator { image: none } QMenu { background: #121a29; border: 1px solid #26334a }
QComboBox { background: #182132; border: 1px solid #26334a; border-radius: 5px; padding: 3px 8px; min-width: 48px } QComboBox:hover { border-color: #3f76a8 } QComboBox::drop-down { border: 0; width: 18px } QComboBox::down-arrow { image: url(ARROW); width: 9px; height: 6px } QComboBox QAbstractItemView { background: #182132; selection-background-color: #14507f; border: 1px solid #26334a }
QSlider::groove:horizontal { height: 4px; background: #26334a; border-radius: 2px } QSlider::sub-page:horizontal { background: #3f76a8; border-radius: 2px } QSlider::handle:horizontal { width: 12px; margin: -5px 0; background: #c9d4e5; border-radius: 6px }
QWidget#panel { background: #0e1420 } QPushButton { background: #182132; border: 1px solid #26334a; border-radius: 5px; padding: 7px 4px; font-weight: bold } QPushButton:hover { border-color: #3f76a8 } QPushButton:pressed { background: #14507f; border-color: #3fa9ff } QLabel#knob { background: #121a29; border: 1px solid #26334a; border-radius: 13px; padding: 5px; color: #6fc3ff }
QToolTip { background: #182132; color: #c9d4e5; border: 1px solid #3f76a8 } QStatusBar QLabel { color: #8b9ab2 } QStatusBar::item { border: 0 }"""
COUNTS_PER_DB = 2.0     # scale of Yaesu's trace, measured with radio/measure_db.py


class Frame:
    """Status of the radio and, in normal mode, Yaesu's trace."""
    def __init__(self, s, trace=None):
        self.trace = None if trace is None else 255 - np.frombuffer(trace, np.uint8)
        u32 = lambda o: int.from_bytes(s[o:o + 4], "big")
        self.freq = u32(116); self.span = SPANS[s[16] & 15] if s[16] & 15 < 10 else 50000
        self.scope_mode = s[16] >> 6; self.first = u32(128)                           # 0 centre, 1 cursor, 2 fixed
        self.centre = u32(128) + self.span // 2 if self.scope_mode else u32(124)      # start of the scope, or the dial
        self.mode = MODES[s[44]] if s[44] < len(MODES) else "?"
        self.smeter, self.tx = s[94], bool(s[6] & 0x80); self.sane = s[16] & 15 < 10 and self.scope_mode < 3 and 30000 <= self.freq <= 75000000      # otherwise the block arrived damaged

    def start(self, span):
        """Where the window will start with another span. CURSOR: where it is, moved just enough to keep the dial inside (MAIN, scope_cursor_follow)."""
        a = self.centre - self.span // 2
        if self.scope_mode == 0: return self.centre - span // 2
        return a if self.scope_mode == 2 or a <= self.freq <= a + span else self.freq if self.freq < a else self.freq - span
    def axis(self):
        """(frequency of point 0, Hz per point) of the trace."""
        df = self.span / POINTS; return self.centre - 425 * df, df


class Row:
    __slots__ = ("f0", "df", "v", "t")     # v: half dB over the noise floor, + 80 (-40 to +87 dB)
    def __init__(self, f0, df, v): self.f0, self.df, self.v, self.t = f0, df, v, time.monotonic()


LONGEST = 1 << 17         # samples of the longest FFT
@functools.lru_cache(8)
def window(n):
    """Blackman-Harris: no false line above -92 dB (plain Blackman leaves them at -58)."""
    x = 2 * np.pi * np.arange(n) / n; return (.35875 - .48829 * np.cos(x) + .14128 * np.cos(2 * x) - .01168 * np.cos(3 * x)).astype(np.float32)


class Spectrum:
    """Spectrum rows: Yaesu's trace or, with I/Q, our own FFT, as fine as the zoom asks for."""
    def __init__(self, view): self.view, self.floor, self.last, self.key, self.hold = view, None, None, None, 0.; self.burst = False; self.x = stream.Samples(); self.mem = np.zeros(1 << 19, np.complex64); self.end = self.due = 0      # consecutive samples kept; those waiting for a row
    def flatten(self, v):
        f = float(np.partition(v, len(v) * 3 // 10)[len(v) * 3 // 10])      # noise floor: 30th percentile
        self.floor = f if self.floor is None or abs(f - self.floor) > 15 else self.floor + .1 * (f - self.floor)
        return np.clip((v - self.floor) * 2 + 80, 0, 255).astype(np.uint8)
    def new_key(self, fr, iq):
        key = (fr.centre, fr.span, iq)
        if key != self.key: self.floor = self.floor if self.key and self.key[1:] == key[1:] else None; self.key = key; self.end = self.due = 0
    def trace(self, fr):
        self.new_key(fr, False); b = fr.trace.tobytes()
        if fr.tx or b == self.last or not fr.trace.any() or time.monotonic() < self.hold: return []        # when the mode changes the radio sends a half-written block or two
        self.last = b; f0, df = fr.axis(); return [Row(f0, df, self.flatten(fr.trace / COUNTS_PER_DB))]
    def iq(self, data, fr):
        """One FPGA frame of I/Q. hold: after a span change, new samples arrive before the status that says so."""
        self.new_key(fr, True); wide = self.x.wide; runs, _ = self.x.feed(data); out = []
        if fr.tx or time.monotonic() < self.hold or self.x.wide != wide: self.end = self.due = 0; return []
        for z, new in runs:
            if new: self.end = self.due = 0
            if self.end + len(z) > len(self.mem): k = min(self.end, LONGEST); self.mem[:k] = self.mem[self.end - k:self.end].copy(); self.end = k
            self.mem[self.end:self.end + len(z)] = z; self.end += len(z); self.due += len(z); out += self.lines(fr)
        return out
    def lines(self, fr):
        """The rows that are due. The FFT is as fine as a pixel, or finer; right after a zoom or a gap it starts with what there is and sharpens."""
        fs = IQ_RATE[fr.span]; m = int(np.ceil(np.log2(fs / self.view.hz))) + self.view.fine; n = min(LONGEST, 1 << max(10, min(m, int(np.log2(fs * 2))))); out = []      # 2 s per row at most
        self.burst = fs > (320000 if self.x.turbo else 210000) / (2 if self.x.wide else 1)
        if self.burst: n = min(n, 8192 if fs < 400000 else 4096 if fs < 1e6 else 2048); hop = int(max(n // 4, min(n, fs / 120)))
        else: hop = int(max(min(n // 4, fs / 20), fs / 120, 1))      # adaptive waterfall: 4 rows per FFT length, 20 to 120 per second
        while self.due >= hop:
            e = self.end - self.due + hop; self.due -= hop; k = min(n, 1 << max(e, 1).bit_length() - 1)
            if k < (n if self.burst else min(1024, fs / 20)): continue
            cut = int((.5 - FLAT) * k); s = np.fft.fftshift(np.fft.fft(self.mem[e - k:e] * window(k)))[cut:k - cut]
            out.append(Row(fr.centre - fs / 2 + cut * fs / k, fs / k, self.flatten(10 * np.log10(s.real ** 2 + s.imag ** 2 + 1e-12) - 10 * np.log10(k))))      # so that the noise is the same for any k
        return out


def to_pixels(v, f0, df, fa, hz, x0, x1):
    """dB of the rows v (..., points) at pixels x0..x1-1 (pixel x = fa + x*hz). Outside the row, -99."""
    n = x1 - x0; N = v.shape[-1]; p = (fa + (np.arange(x0, x1 + 1) - .5) * hz - f0) / df      # edges of each pixel, in points
    if hz <= df: c = np.clip((p[:-1] + p[1:]) / 2, 0, N - 1.001); i = c.astype(int); k = (c - i).astype(np.float32); o = v[..., i] * (1 - k) + v[..., i + 1] * k
    else: o = np.maximum.reduceat(v, np.clip(np.ceil(p).astype(int), 0, N - 1), axis=-1)[..., :n]   # several points per pixel: the maximum, not to lose signals, minus what that maximum raises the noise
    k = max(hz / df / 2, 1); o = o.astype(np.float32) / 2 - 40 - max(0., 10 * np.log10(np.log(k) + .5772 + .5 / k)); o[..., (p[1:] < 0) | (p[:-1] > N - 1)] = -99
    return o


# of the spectrum: background; fill and average line, from the bottom (0) to the top (1); live line, peaks and grid; numbers of the levels and of the frequencies, and what is behind them;
# strong: fill and line when the colour tells the strength (None: those of the waterfall)
Ink = collections.namedtuple("Ink", "back fill line live peak grid level mark axis strong", defaults=(None,))
INK = {"": Ink((7, 10, 17), ((0, (12, 32, 58)), (1, (32, 78, 108))), ((0, (216, 240, 255)),), (70, 130, 180, 110), (220, 160, 60, 130), (120, 160, 210, 38), (127, 142, 166), (169, 184, 207), (14, 20, 32)),
       "Thetis": Ink((0, 0, 0), ((0, (28, 86, 57)),), ((0, (44, 222, 44)),), (60, 170, 80, 90), (150, 150, 150, 150), (255, 255, 255, 48), (238, 238, 60), (238, 238, 60), (0, 0, 0)),
       # after the skin of that name for Thetis, by OE3IDE
       "AnanSmart": Ink((0, 22, 37), ((0, (56, 96, 18)), (.13, (122, 128, 20))), ((0, (246, 240, 24)),), (190, 180, 60, 70), (150, 165, 175, 130), (150, 190, 200, 46), (92, 176, 140), (92, 176, 140), (0, 16, 28),
                        (((0, (56, 96, 18)), (.13, (122, 128, 20)), (.34, (142, 88, 30)), (.56, (145, 38, 32))), ((0, (200, 220, 20)), (.13, (246, 240, 24)), (.34, (255, 150, 20)), (.56, (255, 44, 28)))))}
def palette(name):
    thetis = [(2 / 9, "#0000ff"), (3 / 9, "#00ffff"), (4 / 9, "#00ff00"), (5 / 9, "#ffff00"), (7 / 9, "#ff0000"), (8 / 9, "#ff00ff"), (1, "#bf7fff")]      # its "enhanced" scale
    k = {"Blue": [(0, "#000008"), (.2, "#001a60"), (.4, "#0060c0"), (.58, "#20c0d0"), (.75, "#f0e060"), (.9, "#f05020"), (1, "#ffffff")],
         "Fire": [(0, "#000000"), (.3, "#500060"), (.55, "#c02040"), (.8, "#ffa020"), (1, "#ffffe0")],
         "Greys": [(0, "#000000"), (1, "#ffffff")],
         "Thetis": [(0, "#000000")] + thetis, "AnanSmart": [(0, "#000088")] + thetis}[name]
    c = np.array([[QColor(h).red(), QColor(h).green(), QColor(h).blue()] for _, h in k]); x = np.linspace(0, 1, 256)
    r, g, b = (np.interp(x, [a for a, _ in k], c[:, i]).astype(np.uint32) for i in range(3))
    return 0xFF000000 | r << 16 | g << 8 | b


class View(QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win; self.setMouseTracking(True); self.setMinimumSize(640, 360)
        self.hist = collections.deque(maxlen=2200); self.lut = palette("Blue"); self.ink = INK[""]; self.by_level = False; self.level, self.gain, self.per_row = 0, 45, 1
        self.fc, self.width_hz, self.fa, self.hz = 14074000., 50000., 0., 1.; self.top = 0; self.ring = None; self.pend = []
        self.avg = self.peak = self.live = self.acc = None; self.show_peak, self.show_avg = True, True; self.slow = 1; self.fine = 0; self.share = .3; self.split = False; self.frame = None; self.mouse = self.press = self.click = None; self.stale = False; self.back = None; self.notch = 0
    # geometry: pixel x of the ring = fa + x*hz; fa is quantised so that the history can be moved pixel by pixel
    def spec_h(self): return int(min(max(100, self.height() * self.share), self.height() - AXIS - 60))
    def set_view(self, fc=None, width=None):
        fc = self.fc if fc is None else fc; w = min(max(width or self.width_hz, 100. if self.win.hires.isChecked() else 500.), SPANS[-1]); lim = self.win.limits()
        if lim: w = min(w, lim[1] - lim[0]); fc = min(max(fc, lim[0] + w / 2), lim[1] - w / 2)
        self.fc, self.width_hz = max(fc, w / 2 + 30010), w; self.update_axes(); self.win.view_changed()
    def update_axes(self):
        d = self.devicePixelRatioF(); W, H = int(self.width() * d), max(1, int((self.height() - self.spec_h() - AXIS) * d)); hz = self.width_hz / W
        fa = round((self.fc - self.width_hz / 2) / hz) * hz
        if self.ring is None or self.ring.shape != (H, W) or hz != self.hz:
            if self.avg is not None:                                                # the curve stretches with the zoom, without waiting for new data
                x = (fa - self.fa + np.arange(W) * hz) / self.hz; self.avg, self.peak, self.live = (np.interp(x, np.arange(len(a)), a, -99, -99).astype(np.float32) for a in (self.avg, self.peak, self.live))
            if self.ring is None or self.ring.shape != (H, W): self.ring = np.full((H, W), self.lut[0], np.uint32)
            self.fa, self.hz, self.top, self.stale = fa, hz, 0, True; return
        s = round((fa - self.fa) / hz); self.fa = fa
        if not s or self.stale: return
        if abs(s) >= W: self.redraw(0, W)
        elif s > 0: self.ring[:, :-s] = self.ring[:, s:]; self.redraw(W - s, W)
        else: self.ring[:, -s:] = self.ring[:, :s]; self.redraw(0, -s)
        for a in (self.avg, self.peak, self.live):
            if a is not None:
                a[:] = np.roll(a, -s)
                if s > 0: a[max(W - s, 0):] = -99
                else: a[:min(-s, W)] = -99
    def fresh(self):
        """The waterfall at the current zoom: once per screen frame, however many notches the wheel has turned."""
        if self.stale: self.stale = False; self.redraw(0, self.ring.shape[1])
    def reset_traces(self): self.avg = self.peak = self.live = None
    def tones(self):
        """Colours of the fill and of the average line, from the bottom of the spectrum to the top."""
        if not self.by_level: return self.ink.fill, self.ink.line
        if self.ink.strong: return self.ink.strong
        at = np.linspace(.22, 1, 14); c = self.lut[(at * 255).astype(int)]; c = np.stack([c >> 16 & 255, c >> 8 & 255, c & 255], 1).astype(int); y = (at * self.gain + 8) / (self.gain + 23)      # where the waterfall has that colour; not its darkest ones: the noise would not be seen
        return tuple(zip(y, (c * .45 + np.array(self.ink.back) * .55).tolist())), tuple(zip(y.tolist(), (c + (255 - c) * (.6 - .4 * at[:, None])).astype(int).tolist()))
    def color(self, v): return self.lut[np.clip((v + self.level) * (255 / self.gain), 0, 255).astype(np.uint8)]
    def redraw(self, x0, x1):
        """Paints columns x0..x1 of all the visible history again."""
        H, k = len(self.ring), self.per_row; self.ring[:, x0:x1] = self.lut[0]; rows = [r for r, _ in zip(reversed(self.hist), range(-(-H // k)))]; i = 0
        while i < len(rows):
            r = rows[i]; j = i + 1
            while j < len(rows) and j - i < 256 and (rows[j].f0, rows[j].df, len(rows[j].v)) == (r.f0, r.df, len(r.v)): j += 1
            c = np.repeat(self.color(to_pixels(np.stack([q.v for q in rows[i:j]]), r.f0, r.df, self.fa, self.hz, x0, x1)), k, axis=0)[:H - i * k]
            self.ring[(self.top + i * k + np.arange(len(c))) % H, x0:x1] = c; i = j
    def settle(self, r):
        """The waterfall row: each one, or the mean power of several (slower, cleaner waterfall)."""
        if self.slow == 1: return r
        k = (r.f0, r.df, len(r.v))
        if self.acc is None or self.acc[0] != k: self.acc = [k, np.zeros(len(r.v)), 0]
        a = self.acc; a[1] += POWER[r.v]; a[2] += 1
        if a[2] < self.slow: return None
        self.acc = None; return Row(r.f0, r.df, np.clip(np.round(20 * np.log10(a[1] / a[2])), 0, 255).astype(np.uint8))
    def add(self, rows):
        self.fresh(); H, W = self.ring.shape
        for r in rows:
            v = self.live = to_pixels(r.v, r.f0, r.df, self.fa, self.hz, 0, W); q = self.settle(r)
            if q is not None:
                self.hist.append(q); c = self.color(v if q is r else to_pixels(q.v, q.f0, q.df, self.fa, self.hz, 0, W))
                for _ in range(self.per_row): self.top = (self.top - 1) % H; self.ring[self.top] = c
            if self.avg is None: self.avg, self.peak = v.copy(), v.copy()
            else: self.avg += np.where((self.avg < -90) | (v < -90), 1, .08) * (v - self.avg); np.maximum(self.peak - .02, v, out=self.peak)
        if rows: self.update()
    def resizeEvent(self, _): self.update_axes()
    def x_to_f(self, x): return self.fa + x * self.devicePixelRatioF() * self.hz
    def f_to_x(self, f): return (f - self.fa) / self.hz / self.devicePixelRatioF()
    def paintEvent(self, _):
        self.fresh(); p = QPainter(self); w, h, sh = self.width(), self.height(), self.spec_h(); d = self.devicePixelRatioF(); H, W = self.ring.shape; y0 = sh + AXIS; k = H - self.top                     # the waterfall: two pieces of the ring, not scaled
        img = QImage(self.ring.data, W, H, W * 4, QImage.Format_RGB32); img.setDevicePixelRatio(d)
        p.drawImage(QPointF(0, y0), img, QRect(0, self.top, W, k))
        if self.top: p.drawImage(QPointF(0, y0 + k / d), img, QRect(0, 0, W, self.top))
        lo, hi = -self.level - 8, self.gain - self.level + 15; y = lambda v: sh - (v - lo) / (hi - lo) * sh; small = QFont("monospace"); small.setPixelSize(11)
        step = next(s for e in range(1, 7) for s in (10 ** e, 2 * 10 ** e, 5 * 10 ** e) if s / self.width_hz * w > 95); f0 = int(self.fa // step + 1); marks = [(int(self.f_to_x(k * step)), k * step) for k in range(f0, int((self.fa + self.width_hz) // step) + 1)]
        dbs = [(int(y(db)), db) for db in range(int(lo // 10 + 1) * 10, int(hi), 10)]; 
        if self.back is None or self.back.shape != (sh, W): self.back = np.empty((sh, W), np.uint32); fill, self.trace = self.tones(); at, rgb = zip(*fill); c = np.stack([np.interp(np.linspace(1, 0, sh), at, v) for v in zip(*rgb)], 1).astype(np.uint32); self.fill = 0xFF000000 | c[:, :1] << 16 | c[:, 1:2] << 8 | c[:, 2:]; self.rows = np.arange(sh, dtype=np.int16)[:, None]
        r, g, b = self.ink.back; self.back.fill(0xFF000000 | r << 16 | g << 8 | b)                                                  # the fill under the average, by hand: with QPainter it took 8 ms per screen frame
        if self.avg is not None and self.show_avg: soft = np.convolve(np.pad(self.avg, 1, "edge"), (.25, .5, .25), "valid"); np.copyto(self.back, self.fill, where=self.rows >= np.clip(y(soft), 0, sh).astype(np.int16))
        p.drawImage(QRect(0, 0, w, sh), QImage(self.back.data, W, sh, W * 4, QImage.Format_RGB32)); p.setPen(QColor(*self.ink.grid))
        for a, _ in dbs: p.drawLine(0, a, w, a)
        for a, _ in marks: p.drawLine(a, 0, a, sh)
        if self.avg is not None:                                                    # live, faint; average, filled; peaks
            def line(v):
                q = QPolygonF(); q.resize(W); a = np.frombuffer(shiboken6.VoidPtr(shiboken6.getCppPointer(q.data())[0], W * 16, True), np.float64).reshape(W, 2); a[:, 0] = np.arange(W) / d; a[:, 1] = np.clip(y(v), 0, sh + 2); return q
            p.setRenderHint(QPainter.Antialiasing)
            if self.live is not None: p.setPen(QColor(*self.ink.live) if self.show_avg else QColor("#8fd0ff")); p.drawPolyline(line(self.live))
            if self.show_peak: p.setPen(QColor(*self.ink.peak)); p.drawPolyline(line(self.peak))
            if self.show_avg: g = QLinearGradient(0, sh, 0, 0); [g.setColorAt(a, QColor(*c)) for a, c in self.trace]; p.setPen(QPen(QBrush(g), 1) if len(self.trace) > 1 else QColor(*self.trace[0][1])); p.drawPolyline(line(soft))
            p.setRenderHint(QPainter.Antialiasing, False)
        fr = self.frame; p.setFont(small)
        if fr:                                                                      # what the radio is not receiving
            a, b = (int(self.f_to_x(f)) for f in self.win.reach())
            for l, r in ((0, min(a, w)), (max(b, 0), w)):
                if r - l > 1: p.fillRect(l, 0, r - l, sh, QColor(14, 20, 32, 120))
        for a, db in dbs: p.fillRect(0, a - 14, 44, 13, QColor(*self.ink.back, 225)); p.setPen(QColor(*self.ink.level)); p.drawText(4, a - 3, "%+d dB" % db)
        p.fillRect(0, sh, w, AXIS, QColor(*self.ink.axis)); p.setPen(QColor("#26334a")); p.drawLine(0, sh, w, sh); p.drawLine(0, y0 - 1, w, y0 - 1)
        for a, f in marks: p.setPen(QColor("#3f5270")); p.drawLine(a, sh, a, sh + 4); p.setPen(QColor(*self.ink.mark)); p.drawText(QRect(a - 60, sh + 4, 120, AXIS - 5), Qt.AlignCenter, ("%.3f" if step >= 1000 else "%.5f" if step < 100 else "%.4f") % (f / 1e6))
        for i in range(100, int(H / d) - 20, 100):                                  # how long ago
            n = int(i * d) // self.per_row
            if n < len(self.hist): a = time.monotonic() - self.hist[-1 - n].t; p.setPen(QColor(200, 212, 230, 130)); p.drawText(QRect(w - 70, y0 + i - 7, 64, 14), Qt.AlignRight | Qt.AlignVCenter, "-%.0f s" % a if a < 100 else "-%d:%02d" % (a // 60, a % 60)); p.drawLine(w - 4, y0 + i, w, y0 + i)
        if fr:
            x = self.f_to_x(fr.freq); c = QColor("#ff5c5c"); p.setPen(QColor(255, 92, 92, 170)); p.drawLine(int(x), 0, int(x), h); p.setPen(Qt.NoPen); p.setBrush(c); p.setRenderHint(QPainter.Antialiasing); p.drawPolygon(QPolygonF([QPointF(x - 7, sh), QPointF(x + 7, sh), QPointF(x, sh + 9)])); p.setBrush(Qt.NoBrush); p.setRenderHint(QPainter.Antialiasing, False)
            if not -8 < x < w + 8: p.setPen(c); p.drawText(QRect(52, 6, w - 60, 16), Qt.AlignLeft if x < 0 else Qt.AlignRight, "◀ dial" if x < 0 else "dial ▶")
        if self.mouse is not None and not self.split:
            x = int(self.mouse.x()); p.setPen(QColor(200, 212, 230, 90)); p.drawLine(x, 0, x, h); i = min(max(int(x * d), 0), W - 1)
            f = round(self.x_to_f(x)); t = "%d.%03d.%03d" % (f // 10 ** 6, f // 1000 % 1000, f % 1000) + ("" if self.avg is None or self.avg[i] < -50 else "  %+.0f dB" % self.avg[i]); n = p.fontMetrics().horizontalAdvance(t) + 14; a = x + 10 if x + 10 + n < w else x - 10 - n
            p.fillRect(a, 24, n, 19, QColor(20, 28, 44, 225)); p.setPen(QColor("#ffe08a")); p.drawText(QRect(a, 24, n, 19), Qt.AlignCenter, t)
    def wheelEvent(self, e):
        """Span by span around the mouse; with Ctrl, free zoom. On the frequency scale, with Shift or with the horizontal wheel, it pans."""
        q = e.angleDelta(); side = q.x() or (q.y() if e.modifiers() & Qt.ShiftModifier or 0 <= e.position().y() - self.spec_h() < AXIS else 0)
        if side: self.win.glide(-side / 1200)
        elif e.modifiers() & Qt.ControlModifier or not self.win.free(): self.zoom(e.position().x(), .8 ** (q.y() / 120))
        else:
            self.notch += q.y(); k = int(self.notch / 120); self.notch -= 120 * k      # touchpads send the notch in pieces
            for _ in range(abs(k)): self.step(e.position().x(), k > 0)
    def step(self, x, closer):
        """The radio's span next to the current width."""
        w = self.width_hz; s = max((s for s in SPANS if s < w - 1), default=SPANS[0]) if closer else min((s for s in SPANS if s > w + 1), default=SPANS[-1]); f = self.x_to_f(x); self.set_view(f + (self.fc - f) * s / w, s); self.update()
    def zoom(self, x, z):
        f = self.x_to_f(x); k = self.width_hz; w = min(max(k * z, 100.), SPANS[-1]); self.set_view(f + (self.fc - f) * w / k, w); self.update()
    def mousePressEvent(self, e):
        self.split = 0 <= e.position().y() - self.spec_h() < AXIS
        if not self.split: self.press = (e.position().x(), self.fc, False); self.dx = 0.
    def mouseMoveEvent(self, e):
        self.mouse = e.position(); on = self.split or 0 <= e.position().y() - self.spec_h() < AXIS and not self.press; self.setCursor(Qt.SplitVCursor if on else Qt.CrossCursor)
        if self.split: self.share = min(max((e.position().y() - AXIS / 2) / self.height(), .12), .8); self.update_axes(); self.update(); return
        if self.press:
            dx = e.position().x() - self.press[0]
            if abs(dx) > 5 or self.press[2]: self.press = (*self.press[:2], True); self.win.lead = 1 if dx < self.dx else -1 if dx > self.dx else self.win.lead; self.dx = dx; self.set_view(self.press[1] - dx * self.devicePixelRatioF() * self.hz)
        self.update()
    def mouseReleaseEvent(self, e):
        if self.press and not self.press[2] and e.button() == Qt.LeftButton:      # wait in case it is the first of a double click, which does not tune
            f = self.x_to_f(e.position().x()); self.click = QTimer(self); self.click.setSingleShot(True); self.click.timeout.connect(lambda: self.win.tune(f)); self.click.start(QApplication.doubleClickInterval())
        self.press = None; self.split = False; self.win.rest()
    def mouseDoubleClickEvent(self, _):
        if self.click: self.click.stop()
        self.press = None
        if not self.split: self.win.home()
    def leaveEvent(self, _): self.mouse = None; self.update()


class Cat:
    """CAT port of the radio (38400 8N1). It only writes the frequency (FA), the mode (MD0, when an SDR program changes it), scope span and mode (SS05, SS06), the start of FIX mode (FD002) and the mode of the modified FPGA; it never transmits."""
    def __init__(self, path, tap=None):
        """tap(bytes): everything the radio says."""
        self.tap = tap; self.heard = b""; self.new = threading.Event(); self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK); a = termios.tcgetattr(self.fd)
        a[0] = a[1] = a[3] = 0; a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL; a[4] = a[5] = termios.B38400; termios.tcsetattr(self.fd, termios.TCSANOW, a); threading.Thread(target=self.listen, daemon=True).start()
    def listen(self):
        while True:
            try:
                if not select.select([self.fd], [], [], .5)[0]: continue
                b = os.read(self.fd, 999)
            except OSError: return                              # cable unplugged
            if not b: return
            self.heard = self.heard[-999:] + b; self.new.set()
            if self.tap: self.tap(b)
    def send(self, s): os.write(self.fd, s.encode())
    def ask(self, q):
        """What the radio answers to q ("SS06;"), without the name and the final ;. None if it does not answer."""
        self.heard = b""; self.send(q); end = time.monotonic() + .25
        while time.monotonic() < end:
            self.new.wait(.02); self.new.clear()
            for m in self.heard.decode(errors="replace").split(";")[:-1]:
                if m.startswith(q[:-1]) and len(m) > len(q) - 1: return m[len(q) - 1:]


class Main(QMainWindow):
    order = Signal(object); sdr = Signal(object, object, object); heard = Signal(object)
    def __init__(self, a):
        super().__init__(); self.a = a; self.setWindowTitle("FT-710"); self.q = collections.deque(maxlen=3000); self.v = View(self); self.setCentralWidget(self.v)
        self.sp = Spectrum(self.v); self.cat = self.sim = self.child = None; self.note = ""; self.click = None; self.paused = False; self.lines = 0; self.count = [0, 0, time.monotonic()]; self.first = True; self.wide = self.bridge = None
        self.setStyleSheet(STYLE.replace("ARROW", os.path.join(os.path.dirname(os.path.abspath(__file__)), "arrow.svg"))); self.keep = QSettings("ft710", "viewer") if getattr(a, "settings", False) else None; t = QToolBar(); t.setMovable(False); t.setContextMenuPolicy(Qt.PreventContextMenu); self.addToolBar(t)
        def label(text, name="name"): l = QLabel(text); l.setObjectName(name); t.addWidget(l); return l
        def button(text, tip): b = QCheckBox(text); b.setToolTip(tip); b.setFocusPolicy(Qt.NoFocus); t.addWidget(b); return b
        def choice(name, items, tip): label(name); c = QComboBox(); c.addItems(items); c.setToolTip(tip); c.setFocusPolicy(Qt.NoFocus); t.addWidget(c); return c
        box = QWidget(); grid = QGridLayout(box); grid.setContentsMargins(12, 10, 12, 10); grid.setHorizontalSpacing(10)
        def aspect(name, x): l = QLabel(name); l.setObjectName("name"); n = grid.rowCount(); grid.addWidget(l, n, 0); grid.addWidget(x, n, 1); return x
        def slider(name, lo, hi, val, fn): s = QSlider(Qt.Horizontal); s.setRange(lo, hi); s.setValue(val); s.setFixedWidth(170); s.valueChanged.connect(fn); return aspect(name, s)
        def look(**k):
            for n, x in k.items(): setattr(self.v, n, x)
            self.v.back = None; self.v.ring is None or self.v.redraw(0, self.v.ring.shape[1]); self.v.update()                          # None: saved settings, before the window has a size
        self.dial = label("-.---.---", "dial"); self.mode = label("", "mode")
        self.span = choice("Span", ["%g kHz" % (s / 1000) for s in SPANS], "How much of the band to show (keys 1 to 0)"); self.span.activated.connect(lambda i: self.set_span(SPANS[i]))
        self.auto = button("Automatic", "The radio follows what you look at: the viewer picks its span and moves its window, without touching the tuning.\nOn closing it leaves the radio as it was"); self.auto.setChecked(True); self.auto.toggled.connect(self.set_auto)
        self.zoomed = QTimer(self); self.zoomed.setSingleShot(True); self.zoomed.timeout.connect(self.steer); self.still = QTimer(self); self.still.setSingleShot(True); self.still.timeout.connect(self.rest); self.lead = 0; self.goal = None; self.tries = 0; self.stuck = self.ours = False; self.seen = self.key = None; self.where = 0; self.same = 0; self.last_trace = 0.; self.back = {}; self.moved = {}      # moved: FIX start set by the viewer -> the one there was
        self.hires = button("High resolution", "Receives raw I/Q from the modified FPGA and computes the spectrum here"); self.hires.toggled.connect(self.set_fast); self.last_iq = self.last_live = self.code = 1; self.fixes = self.odd = self.again = 0; self.coded = 0.; self.code = 1
        self.follow = button("Follow dial", "If you turn the dial out of the view, the view goes after it"); self.follow.setChecked(True)
        fine = choice("Detail", ["Normal", "Fine", "Maximum"], "With high resolution: points finer than a pixel. Brings out weak carriers and CW; fast things look more blurred.\nIn any case, the more zoom, the finer"); fine.currentIndexChanged.connect(lambda i: setattr(self.v, "fine", (0, 2, 4)[i]))
        pal = aspect("Color", QComboBox()); pal.addItems(["Blue", "Fire", "Greys", "Thetis", "AnanSmart"]); pal.currentTextChanged.connect(lambda n: (look(lut=palette(n), ink=INK.get(n, INK[""])), self.strength.setChecked(n == "AnanSmart")))
        speed = choice("Waterfall", ["Automatic", "Medium", "Slow"], "Automatic: up to 120 rows per second, depending on the zoom.\nSlower: each row averages several and weak signals show better"); speed.currentIndexChanged.connect(lambda i: setattr(self.v, "slow", (1, 3, 10)[i]))
        bright = slider("Brightness", -20, 20, 0, lambda x: look(level=x)); contrast = slider("Contrast", 15, 100, 70, lambda x: look(gain=115 - x)); thick = slider("Row height", 1, 6, 1, lambda x: look(per_row=x))
        def both(on, text, name): b = QCheckBox(text); b.setChecked(True); b.toggled.connect(lambda x: (setattr(self.v, name, x), self.v.update())); grid.addWidget(b, on, 1); return b
        n = grid.rowCount(); self.peaks = both(n, "Peaks  (P)", "show_peak"); self.mean = both(n + 1, "Average  (M)", "show_avg"); b = self.strength = QCheckBox("Color by strength  (S)"); b.setToolTip("The spectrum takes the color of the waterfall: the stronger the signal, the hotter"); b.toggled.connect(lambda x: look(by_level=x)); grid.addWidget(b, n + 2, 1); menu = QMenu(self); act = QWidgetAction(menu); act.setDefaultWidget(box); menu.addAction(act)
        self.hand = panel.Hand(self.tell); self.order.connect(self.hand.order); self.panel = None; self.said = None; b = self.panel_button = QToolButton(); b.setText("Radio screen"); b.setToolTip("The radio's touch screen, keys and knobs from here (display firmware with display/remote.c)"); b.setFocusPolicy(Qt.NoFocus); b.clicked.connect(self.open_panel); b.setEnabled(not getattr(a, "view_only", False)); t.addWidget(b)
        self.share = button("SDR programs", "SDR++, SDR Console and others can use the radio: it appears on the network as a Hermes-Lite 2.\nWhile one is receiving, it decides the window of the radio"); self.share.toggled.connect(self.set_share)
        self.link = button("Link dial", "When you tune in the SDR program, the radio's dial goes there too.\nAnd the other way round if the program has a TCI server on this computer (Station Master Pro, Thetis...),\nand then the mode goes along as well: LSB, USB, CW...\nNever while transmitting"); self.link.setChecked(True); self.link.toggled.connect(self.set_link); self.tci = tci.Tci(self.heard.emit); self.heard.connect(self.hear_dial); self.tied = False; self.told = {}; self.voice = self.radio = self.mood = ""; self.near = 0; self.program = 0; self.turned = (0, 0.)      # program: where its dial is; turned: the last frequency sent to the radio, and when; tied: there is TCI; told: frequencies sent to the program, and when
        self.turning = QTimer(self); self.turning.setSingleShot(True); self.turning.timeout.connect(lambda: self.turn(self.program))
        b = QToolButton(); b.setText("Look"); b.setMenu(menu); b.setPopupMode(QToolButton.InstantPopup); b.setFocusPolicy(Qt.NoFocus); t.addWidget(b)
        self.settings = {"detail": (fine.currentIndex, fine.setCurrentIndex), "color": (pal.currentIndex, pal.setCurrentIndex), "strength": (lambda: int(self.strength.isChecked()), lambda x: self.strength.setChecked(bool(x))), "waterfall": (speed.currentIndex, speed.setCurrentIndex), "brightness": (bright.value, bright.setValue), "contrast": (contrast.value, contrast.setValue), "row": (thick.value, thick.setValue),
                         "peaks": (lambda: int(self.peaks.isChecked()), lambda x: self.peaks.setChecked(bool(x))), "average": (lambda: int(self.mean.isChecked()), lambda x: self.mean.setChecked(bool(x))), "share": (lambda: int(self.v.share * 100), lambda x: setattr(self.v, "share", x / 100)), "auto": (lambda: int(self.auto.isChecked()), lambda x: self.auto.setChecked(bool(x))), "follow": (lambda: int(self.follow.isChecked()), lambda x: self.follow.setChecked(bool(x))), "link": (lambda: int(self.link.isChecked()), lambda x: self.link.setChecked(bool(x)))}
        for n, (_, put) in self.settings.items():
            if self.keep and self.keep.contains(n): put(int(self.keep.value(n)))
        self.wish = bool(self.keep and int(self.keep.value("high", 0)))      # high resolution was on the last time
        if self.keep: self.back, self.moved = json.loads(self.keep.value("give_back", "[{}, {}]"))      # the viewer did not close properly: there are still things to give back
        hint = QLabel("wheel: span  ·  Ctrl+wheel: free zoom  ·  drag: pan  ·  click: tune  ·  double click: back to the dial"); self.statusBar().addPermanentWidget(hint)
        self.stat = QLabel(); self.statusBar().addWidget(self.stat); self.sim = self.cat = Sim(a.iq) if a.sim else None; self.rec = open(a.record, "ab") if a.record else None
        self.sdr.connect(self.serve)
        if getattr(a, "bridge", False): self.share.setChecked(True)
        self.port = catport.Port(a.share_cat, self.send, self.order.emit, lambda: self.said) if getattr(a, "share_cat", None) else None
        threading.Thread(target=self.reader, daemon=True).start(); self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(16)
    # ---- input
    def reader(self):
        cut = stream.Units(); last = None
        def feed(b):
            nonlocal last
            if self.rec: self.rec.write(b)
            iq = []
            for u in cut.feed(b):
                if u[0] in ("block", "status"):
                    if u[1] == last: continue                           # the radio repeats the block until it has another
                    last = u[1]
                self.q.append(u)
                if u[0] == "fpga": iq.append(u[1])
            if (b := self.bridge) and (fr := self.v.frame): b.put(iq, 0 if fr.tx else fr.centre, round(125e6 / IQ_RATE[fr.span]))
            self.junk = cut.junk
        if self.sim: self.sim.run(feed); return
        if self.a.file:
            f = open(self.a.file, "rb")
            while b := f.read(16384): feed(b); time.sleep(len(b) / self.a.bytes)
            return
        while True:                                             # radio off: the reader ends at once; keep trying
            self.open_cat(); self.child = subprocess.Popen([sys.executable, self.a.reader, self.a.lib], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            while b := self.child.stdout.read(16384): self.note = "No scope data from the radio: is it off?" if b == b[:1] * len(b) else ""; feed(b)
            self.child.wait(); self.note = "No scope data: the radio is off or another program is using it. Still trying."; time.sleep(2)
    def open_cat(self):
        if self.cat or self.a.view_only: return
        for p in [self.a.cat] if self.a.cat else sorted(glob.glob(CAT_PORT))[:1]:
            try: self.cat = Cat(p, lambda b: self.port and self.port.answer(b))
            except OSError: pass
    def send(self, s):
        if not self.cat: return
        try: self.cat.send(s)
        except OSError: self.cat = None                         # cable unplugged: open_cat opens it again
    def open_panel(self):
        if not self.panel: self.panel = panel.Panel(self.hand, self.keep); self.panel.setStyleSheet(self.styleSheet()); self.panel.resize(820, 640)
        self.panel.show(); self.panel.raise_(); self.panel.able(self.said)
    def tell(self, m):
        """A message for display/remote.c, through the reader."""
        try: self.child and (self.child.stdin.write(m), self.child.stdin.flush())
        except OSError: pass                                    # the reader is starting again
    def set_share(self, on):
        """The bridge for SDR programs (bridge.py)."""
        if self.bridge: self.bridge.close(); self.bridge = None
        if on: self.bridge = bridge.Bridge(self.sdr.emit)
        elif self.wide: self.serve(0, 0, 0)
    def serve(self, f, width, dial):
        """An SDR program, tuned to dial, asks for width Hz around f, or has gone (0). It needs the I/Q and the automatic window."""
        if f < 0: self.share.setChecked(False); self.statusBar().showMessage("SDR programs: UDP port 1024 is taken, perhaps by another viewer.", 8000); return
        before, self.wide = self.wide, (f, width) if f else None; self.log("SDR program: %s" % (self.wide,)); fr = self.v.frame
        if not before or not f: self.set_link(self.link.isChecked(), False)
        if not f: self.program = 0; self.turning.stop(); self.view_changed(); return
        was = self.program
        if not self.tied: self.program = dial
        if self.tied: pass                                      # it says itself where its dial is
        elif was and dial != was and self.link.isChecked():
            if not self.turning.isActive(): self.turning.start(40)      # a turn of the wheel is many small steps
        elif fr and not self.turning.isActive() and abs(f - (self.turned[0] if time.monotonic() - self.turned[1] < 1 else fr.freq)) > 500000: self.turn(f)      # another band: the filters in front of the converter follow the dial
        if before and before[1] == width and before[0] == f: return
        self.auto.setChecked(True); self.hires.setChecked(True); self.v.set_view(f, min(width, 275000)) if not before or before[1] != width or not self.reach()[0] < self.v.fc < self.reach()[1] else self.view_changed()
    def set_link(self, on, now=True):
        self.tci.enable(bool(on and self.wide))
        if on and now and self.program and not self.tied: self.turn(self.program)
    def hear_dial(self, f):
        """From the program, by TCI. On connecting it goes to where the radio is; from then on, whichever moves takes the other along."""
        if isinstance(f, str): self.hear_mode(f); return
        if f <= 0:
            self.tied = f == 0 and bool(self.wide); self.told = {}; self.log("TCI: %s" % ("connected" if self.tied else "closed"))
            if self.tied and self.v.frame: self.program = 0; self.turned = (0, 0.); self.tell_dial(self.v.frame.freq); self.voice = self.radio = ""
        elif self.tied and time.monotonic() - self.told.get(f, -9) > 3 and abs(f - self.program) > 5:      # not the echo of what it was told, which may come late
            self.program = f
            if not self.turning.isActive(): self.turning.start(40)
    def tell_dial(self, f):
        """The radio is at f: the program goes there too, unless it is the radio that has not yet arrived where the program sent it."""
        now = time.monotonic()
        if not self.tied or abs(f - self.program) <= 5 or self.turning.isActive() or now - self.turned[1] < .5 or now - max(self.told.values(), default=0) < .08: return
        self.told = {k: t for k, t in self.told.items() if now - t < 3}; self.told[f] = now; self.program = f; self.tci.tune(f)
    def hear_mode(self, m):
        code, right = tci.MODES[m]; fr = self.v.frame
        if self.tied and fr and not fr.tx and fr.mode not in right.split() and time.monotonic() - self.told.get(m, -9) > 3: self.told = {k: t for k, t in self.told.items() if not isinstance(k, str)}; self.voice = right; self.send("MD0%s;" % code)
    def tell_mode(self, m):
        """The radio is in mode m: the program goes to it, unless it was the program that asked for it. voice: the modes both agree on."""
        if not self.tied or m == self.radio or m == "?": return
        self.radio = m
        if m not in self.voice.split(): self.voice = m; self.told[self.tci.mode(m)] = time.monotonic()
    def turn(self, f):
        """The radio's dial, moved by an SDR program."""
        if self.v.frame and not self.v.frame.tx and 30000 <= f <= 75000000: self.turned = (f, time.monotonic()); self.tune(f)
    def aim(self): return (self.wide[0], min(self.wide[1], 275000)) if self.wide else (self.v.fc, self.v.width_hz)      # what the radio has to receive
    def want(self, span):
        """Value of register 0x2E with the best quality that fits each span."""
        if not self.hires.isChecked(): return 1
        if self.said: return 0x7801 if span <= 100000 else 0x3801              # display 01-93 comes with FPGA v13: the fast link
        return 0x6001 if span <= 50000 else 0x2001
    def go(self, code, wait=lambda f: QTimer.singleShot(100, f)):
        """Writes the register. The fast link of v13 is left in two steps: first the stream, then the shape of its clock."""
        if code != 1 or not self.said: self.send("SPSW002E%04X;" % code); return
        self.send("SPSW002E0801;"); wait(lambda: self.code == 1 and self.send("SPSW002E0001;"))
    def set_fast(self, on):
        self.last_iq = time.monotonic()                         # time allowed for the first frame with I/Q
        if self.v.frame: self.v.set_view()
        if self.cat: self.set_code(self.want(self.v.frame.span if self.v.frame else 50000))
        elif on and not self.a.file: self.hires.setChecked(False)
    def log(self, text):
        """What happens on the link, in ~/.cache/ft710-viewer.log."""
        if self.keep: p = os.path.expanduser("~/.cache"); os.makedirs(p, exist_ok=True); open(p + "/ft710-viewer.log", "a").write(time.strftime("%F %T ") + text + "\n")
    def set_code(self, code): self.log("register %04X, span %s" % (code, self.v.frame and self.v.frame.span)); self.code = code; self.coded = time.monotonic(); self.again = 0; self.sp.hold = max(self.sp.hold, time.monotonic() + .15); self.go(code)
    def check_fast(self, fr, got):
        now = time.monotonic(); on = self.hires.isChecked()
        if got:
            if on: self.last_iq = now; self.again = 0
            elif not self.coded or now - self.coded > 4 and now - self.last_iq > 4: self.hires.blockSignals(True); self.hires.setChecked(True); self.hires.blockSignals(False); self.last_iq = self.coded = now; self.v.frame and self.v.set_view()      # it was already on
        elif self.cat and self.v.frame and not self.v.frame.tx and now - self.last_live < .3 and (on or self.last_trace):      # the radio is alive, but not sending what was asked for
            # DISPLAY 01-91 does not realign after losing something, and that is common when the mode goes on or off: split frames, or a stopped scope. Go to the other mode and back until it gets it right
            if now - max(self.last_iq if on else self.last_trace, self.coded) > (.45 if self.again < 15 else 5):
                self.coded = now + .15; self.again += 1; self.fixes += 1; self.log("no %s: realigning (%d)" % ("I/Q" if on else "trace", self.again)); self.sp.hold = max(self.sp.hold, now + .2); self.send("SPSW002E%04X;" % ((0x0801 if self.said else 1) if on else 0x3801 if self.said else 0x2001)); QTimer.singleShot(150, lambda: self.hires.isChecked() == on and self.go(self.code))
            if on and now - self.last_iq > 5: self.log("no I/Q: turning it off"); self.hires.setChecked(False); self.statusBar().showMessage("No I/Q: the radio does not have the modified firmware, or it has restarted. Back to Yaesu's trace.", 8000)
        elif on and now - self.last_iq > 5:
            self.log("no I/Q: turning it off"); self.hires.setChecked(False); self.statusBar().showMessage("No I/Q: the radio does not have the modified firmware, or it has restarted. Back to Yaesu's trace.", 8000)
        if on and fr and self.same > 1 and self.cat and self.want(fr.span) != self.code: self.set_code(self.want(fr.span))      # not on a single status: it may be damaged
    def closeEvent(self, e):
        self.timer.stop(); self.panel and self.panel.close(); self.hand.let_go(); self.port and self.port.close(); self.tci.close(); self.bridge and self.bridge.close()
        if self.keep: [self.keep.setValue(n, get()) for n, (get, _) in self.settings.items()]; self.keep.setValue("window", self.saveGeometry()); self.keep.setValue("high", int(self.hires.isChecked()))
        if self.hires.isChecked(): self.code = 1; self.go(1, self.soon)
        self.restore()
        if self.hires.isChecked() and self.cat: self.hide(); self.normal()
        if self.child: self.child.terminate()
        e.accept()
    def soon(self, f): time.sleep(.1); f()
    def normal(self):
        """On closing: leave the radio in its normal mode with its scope running (DISPLAY 01-91: check_fast)."""
        for k in range(16):
            self.go(1, self.soon); end = time.monotonic() + .3; self.q.clear()
            while time.monotonic() < end:
                time.sleep(.02)
                if sum(kind == "block" for kind, _ in list(self.q)) > 2: self.log("the radio's scope is running (%d)" % k); return
            self.send("SPSW002E%04X;" % (0x3801 if self.said else 0x2001)); time.sleep(.15)
        self.go(1, self.soon); self.log("the radio's scope does not start")
    def tick(self):
        rows = []; fr = None; got = False
        while self.q:
            kind, b = self.q.popleft()
            if kind in ("screen", "torn"): self.panel and self.panel.packet(kind, b); continue
            self.count[0] += 1
            if kind == "fpga":
                got = True
                if self.v.frame: rows += self.sp.iq(b, self.v.frame)
                continue
            self.last_live = time.monotonic()
            if kind == "status": self.last_trace = self.last_trace or self.last_live
            if (can := {b"RC01": 1, b"RC02": 2, b"RC03": 2}.get(b[192 if kind == "status" else 3104:][:4], 0)) != self.said: self.said = can; self.panel and self.panel.able(can)
            new = Frame(b[4:155]) if kind == "status" else Frame(b[2916:3067], b[:850])
            if not new.sane: self.odd += 1; continue
            fr = self.v.frame = new
            if kind == "block":
                self.last_trace = self.last_live
                if not self.hires.isChecked(): self.again = 0
            self.watch(fr)
            if fr.trace is not None: rows += self.sp.trace(fr)
        if self.panel: self.panel.refresh()
        if fr:
            f = "%d.%03d.%03d" % (fr.freq // 10 ** 6, fr.freq // 1000 % 1000, fr.freq % 1000); m = fr.mode + ("  TX" if fr.tx else "")
            if (f, m) != (self.dial.text(), self.mode.text()): self.dial.setText(f); self.mode.setText(m); self.dial.setProperty("tx", fr.tx); self.dial.style().polish(self.dial); self.setWindowTitle("FT-710  %s %s" % (f, m)); self.v.update()
        self.check_fast(fr, got)
        self.lines += len(rows)
        if not self.paused: self.v.add(rows)
        dt = time.monotonic() - self.count[2]
        if self.note: self.stat.setText(self.note)
        elif dt > 1 and self.v.frame:
            r = rows[-1] if rows else self.v.hist[-1] if self.v.hist else None
            x = self.sp.x; kind = "" if r is None else "%s, %.1f Hz per point" % ("Yaesu's trace" if not (self.sp.key and self.sp.key[2]) else "%s I/Q, %d bits" % ("burst" if self.sp.burst else "continuous", 16 if x.wide else 8), r.df)
            w = self.v.width_hz; self.span.setCurrentIndex(SPANS.index(round(w)) if round(w) in SPANS else -1); self.span.setPlaceholderText("%.3g kHz" % (w / 1000))
            self.stat.setText("%.0f frames/s   |   %s   |   radio at %g kHz, %d rows/s%s" % (self.count[0] / dt, kind, self.v.frame.span / 1000, round(self.lines / dt), "   |   %d frames lost" % x.lost if x.lost else "") + ("   |   realigned %d times" % self.fixes if self.fixes else "")); self.count = [0, 0, time.monotonic()]; x.lost = self.lines = 0
    # ---- commands
    def tune(self, f): self.send("FA%09d;" % (round(f / 10) * 10))
    def set_span(self, s):
        """Show s Hz. In automatic, without moving (or around the dial, if it is in view); otherwise, the radio's span."""
        fr = self.v.frame
        if not fr: return
        if self.free(): self.v.set_view(fr.freq if abs(fr.freq - self.v.fc) < self.v.width_hz / 2 else self.v.fc, s)
        elif self.cat: self.sp.hold = time.monotonic() + .3; self.send("SS05%d0000;" % SPANS.index(s))
    def home(self):
        """To the dial. If already there, the same as the radio's screen."""
        fr = self.v.frame
        if not fr: return
        near = abs(self.v.fc - fr.freq) < .02 * self.v.width_hz; self.v.set_view(fr.centre, fr.span) if near or not self.free() else self.v.set_view(fr.freq)
    # ---- automatic: the radio's window goes after the view
    def half(self, s): return FLAT * IQ_RATE[s] if self.hires.isChecked() else s / 2          # with I/Q more than the span is received
    def reach(self, s=None):
        """From where to where there is data with span s, or with the current one."""
        fr = self.v.frame; s = s or fr.span; c = fr.start(s) + s / 2; return c - self.half(s), c + self.half(s)
    def free(self): return bool(self.auto.isChecked() and self.cat and not self.stuck)
    def limits(self): return None if self.free() and not self.wide or not self.v.frame else self.reach()
    def pick(self, width):
        """If width is one of the radio's spans, that one; otherwise the smallest that covers it."""
        return int(width) if width in SPANS else next((s for s in SPANS if 2 * self.half(s) >= width * .999), SPANS[-1])
    def glide(self, k):
        """Moves the view k widths."""
        self.lead = 1 if k > 0 else -1; self.v.set_view(self.v.fc + k * self.v.width_hz); self.still.start(300)
    def rest(self): self.lead = 0; self.view_changed()
    def short(self):
        """Is the view outside what is received? While dragging, already when it comes near the edge."""
        a, b = self.reach(); fc, w = self.aim(); lo, hi = fc - w / 2, fc + w / 2; m = max(b - a - w, 0) / 8; tol = .004 * w + 20
        return lo < a - tol + (m if self.lead < 0 else 0) or hi > b + tol - (m if self.lead > 0 else 0)
    def view_changed(self):
        """If part of the band is missing, the command goes out now; if it is only to sharpen, when the view stops moving."""
        if self.first or not self.free(): return               # first: where the radio is, is not known yet
        wait = 15 if self.short() else 120
        if not self.zoomed.isActive() or wait < self.zoomed.remainingTime() or wait == self.zoomed.interval() == 120: self.zoomed.start(wait)
    def steer(self):
        fr = self.v.frame; now = time.monotonic()
        if self.first or not self.free() or fr.tx: return
        if self.goal: self.zoomed.start(30); return                                    # it has not done the previous one yet
        fc, w = self.aim(); s = self.pick(w if self.hires.isChecked() or not self.lead else w * 1.3)      # Yaesu's trace ends where the view does: while dragging, one span more
        if (s == fr.span or self.lead and fr.span > s) and not self.short() and (s != w or self.lead or abs(fr.centre - fc) <= 30): return      # at rest, the same window as the radio
        start = max(int(round((fc + self.lead * .7 * (self.half(s) - w / 2)) / 10) * 10 - s // 2), 30010)
        if fr.scope_mode == 2 and fr.span == s and abs(fr.first - start) <= 30: return      # there already: nothing better to ask for
        old = self.cat.ask("FD002;"); mode = None if self.ours else self.cat.ask("SS06;")      # each band has its own FIX start: always ask for it before changing it
        if not old or not self.ours and not mode: self.give_up("The radio does not answer: leaving it as it is."); return
        old = str(int(old))
        old = self.moved.get(old, old)
        while self.moved.get(str(start), old) != old: start += 10                      # that start is already the mark of another band
        self.moved[str(start)] = old
        if not self.ours: self.back = self.back or {"SS06": mode, "SS05": "%d0000" % SPANS.index(fr.span)}; self.ours = True; self.fix = "2" if mode[0] in "012" else "9" if mode[0] in "369" else "A"
        if self.keep: self.keep.setValue("give_back", json.dumps([self.back, self.moved]))
        self.goal = (start, s); self.asked = now; self.tries += 1; self.sp.hold = now + .6; self.log("window at %d, span %d" % self.goal)
        self.send("FD002%09d;" % start + ("SS05%d0000;" % SPANS.index(s) if s != fr.span else "") + ("SS06%s0000;" % self.fix if fr.scope_mode != 2 else ""))
    def give_up(self, why): self.stuck = True; self.goal = None; self.sp.hold = 0.; self.statusBar().showMessage(why, 8000); self.log(why); self.v.set_view()
    def watch(self, fr):
        """With each status of the radio: has it obeyed? has the operator touched it? has the dial gone away? A single status may be damaged: only what repeats counts."""
        now = time.monotonic(); key = (fr.freq, fr.span, fr.scope_mode)
        if fr.tx: return                                        # on transmit the scope changes by itself
        self.same = self.same + 1 if key == self.key else 1; self.key = key
        if self.same > 1 or abs(fr.freq - self.near) < 20000: self.tell_dial(fr.freq)
        if fr.mode == self.mood: self.tell_mode(fr.mode)
        self.near = fr.freq; self.mood = fr.mode
        if self.first:
            if self.same < 2: return
            self.first = False; self.seen = key; self.where = fr.centre; self.v.set_view(fr.centre, fr.span)
            if self.wish and self.cat: self.hires.setChecked(True)
            return
        if self.goal:
            if fr.scope_mode == 2 and abs(fr.first - self.goal[0]) <= 1 and fr.span == self.goal[1]: self.goal = None; self.tries = 0; self.sp.hold = now + .06; self.took = now - self.asked; self.seen = (self.seen[0], fr.span, 2); self.log("done in %.0f ms" % (1000 * self.took)); self.view_changed()
            elif now - self.asked > .6:                         # it takes 40 to 120 ms
                self.goal = None; self.sp.hold = 0.
                if self.tries >= 4: self.give_up("The radio does not move its window: staying inside what it receives.")
                else: self.steer()
            return
        if self.same < 3 and not (key[1:] == self.seen[1:] and abs(fr.freq - self.seen[0]) < 20000): return
        seen, self.seen = self.seen, key
        if self.stuck and abs(fr.freq - seen[0]) > 100000: self.stuck = False; self.tries = 0; self.view_changed()      # outside the bands the radio refuses some windows: elsewhere it may not
        if self.free():
            if self.ours and fr.scope_mode != 2: self.back = {}; self.ours = False; self.auto.setChecked(False); self.statusBar().showMessage("The scope mode was changed on the radio: no longer moving it. Press Automatic to go on.", 8000); self.log("mode changed on the radio"); return
            where, self.where = self.where, fr.centre
            if fr.span != seen[1]: self.v.set_view(fr.centre, fr.span); return             # the span was changed on the radio
            if fr.centre != where and not self.ours and abs(self.v.fc - where) <= 30 and not self.v.press: self.v.set_view(fr.centre); return      # until the view is touched, the same as the radio
            if fr.centre != where and self.ours: self.view_changed()      # the dial has gone to another band, whose FIX start is another, though it is still in view
        else: self.v.set_view()                                 # inside what it receives
        if fr.freq != seen[0] and self.follow.isChecked() and not self.v.press and abs(fr.freq - self.v.fc) > .46 * self.v.width_hz: self.v.set_view(fr.freq)
    def set_auto(self, on):
        self.stuck = False; self.tries = 0
        if on: self.view_changed()
        else: self.restore(); self.v.frame and self.v.set_view()
    def restore(self):
        """Gives back the mode, span and FIX start of this band that there were."""
        if self.cat and (self.back or self.moved):
            now = self.cat.ask("FD002;"); old = now and self.moved.pop(str(int(now)), None); s = "FD002%09d;" % int(old) if old else ""
            if self.ours or self.back: s += "".join("%s%s;" % (k, v) for k, v in self.back.items())
            if s:
                self.send(s); time.sleep(.1); m = self.cat.ask("SS06;")
                if m and self.back.get("SS06", m) != m: self.send(s)      # in case it was lost
                self.log("given back: " + s)
        self.back = {}; self.moved = {} if len(self.moved) > 500 else self.moved; self.ours = False; self.goal = None
        if self.keep: self.keep.setValue("give_back", json.dumps([self.back, self.moved]))
    def keyPressEvent(self, e):
        k = e.text().lower()
        if k in "1234567890" and k: self.set_span(SPANS["1234567890".index(k)])
        elif k == "p": self.peaks.toggle()
        elif k == "m": self.mean.toggle()
        elif k == "s": self.strength.toggle()
        elif k == "r": self.v.hist.clear(); self.v.reset_traces(); self.v.redraw(0, self.v.ring.shape[1])
        elif k == "f": self.setWindowState(self.windowState() ^ Qt.WindowFullScreen)
        elif k == " ": self.paused = not self.paused; self.statusBar().showMessage("Paused: space to go on") if self.paused else self.statusBar().clearMessage()
        elif k in "+-" and k: self.v.zoom(self.v.width() / 2, .8 if k == "+" else 1.25)
        elif e.key() in (Qt.Key_Left, Qt.Key_Right): self.glide(.1 if e.key() == Qt.Key_Right else -.1)
        self.v.update()


class Sim:
    """A make-believe FT-710: a synthetic band, the radio's format and its CAT commands, which it takes as long to obey as the real one."""
    def __init__(self, iq):
        self.iq, self.freq, self.span = iq, 7141900, 100000; self.mode = 1; self.cursor = 7125000; self.fix = {}; self.todo = []; self.got = []; self.delay = .06; self.deaf = False; self.layout = "7"; self.voice = 9
        self.fc = 0; self.rest = np.zeros(0); self.rng = np.random.default_rng(1); self.t = 0.
        self.sig = [(7000000 + 1000 * o, a, k) for o, a, k in [(10.02, 25, 5), (10.6, 18, 7), (13.4, 30, 3), (21, 14, 9), (40.05, 22, 0), (74.5, 24, 0), (74.9, 18, 0), (75.3, 27, 0), (75.8, 15, 0), (141.9, 20, 0), (142.6, 14, 4), (150.06, 9, 0), (199.3, 12, 0)] + [(200 + 5 * i, 22 + 13 * (i * 7 % 5) / 2, 0) for i in range(3, 50, 2)] + [(520 + 37 * i, 18 + 3 * (i % 4), 0) for i in range(12)]]
    def band(self): return self.freq // 1000000
    def centre(self): return self.freq if self.mode == 0 else (self.cursor if self.mode == 1 else self.fix.get(self.band(), self.band() * 1000000)) + self.span // 2
    def ask(self, q): return None if self.deaf else {"SS06;": self.layout + "0000", "FD002;": "%09d" % self.fix.get(self.band(), self.band() * 1000000)}[q]
    def send(self, s):
        for c in s.split(";")[:-1]: self.got.append(c); self.deaf or self.todo.append((time.monotonic() + self.delay, c))
    def obey(self):
        while self.todo and self.todo[0][0] <= time.monotonic():
            c = self.todo.pop(0)[1]
            if c[:4] == "SPSW": self.iq = bool(int(c[8:], 16) & 0x2000)
            elif c[:4] == "SS05": self.span = SPANS[int(c[4])]
            elif c[:4] == "SS06": self.layout = c[4]; self.mode = {"0": 0, "3": 0, "4": 0, "1": 1, "6": 1, "7": 1}.get(c[4], 2)
            elif c[:5] == "FD002": self.fix[self.band()] = int(c[5:])
            elif c[:2] == "FA": self.freq = int(c[2:])
            elif c[:3] == "MD0": self.voice = "12735D4B8CAF69E".index(c[3])      # in the order of MODES
            self.cursor = self.freq if self.freq < self.cursor else max(self.cursor, self.freq - self.span)      # MAIN, scope_cursor_follow
    def signal(self, n, fs):
        t = self.t + np.arange(n) / fs; c = self.centre(); z = (self.rng.normal(size=n) + 1j * self.rng.normal(size=n)) * 10 ** (-90 / 20) * np.sqrt(fs / 100)
        on = [(f - c, 10 ** ((a - 90) / 20) * 1.4, k) for f, a, k in self.sig if abs(f - c) < fs / 2]
        if on: d, a, k = np.array(on).T[:, :, None]; z += (a * np.exp(2j * np.pi * d * t) * ((k == 0) | (np.sin(t * k * 2) > 0))).sum(0)
        return z
    def frame(self, z, wide, cont=True):
        """One FPGA frame (fpga/stream.v): header and up to 376 words of 36 bits, the rest empty."""
        self.fc = self.fc + 1 & 255; w = np.full(377, 15 << 32 | self.fc << 24 | cont << 22 | 1 << 20 | 0xA5C3E | wide, np.uint64); w[0] |= np.uint64(3 << 22); n = 1 if wide else 2; z = z[:len(z) // n * n].reshape(-1, n)
        if len(z):
            top = np.max(np.maximum(np.abs(z.real), np.abs(z.imag)), 1); e = np.clip(np.floor(-np.log2(top + 1e-12)), 0, 11).astype(int); full = 32768 if wide else 128
            m = lambda v: (np.clip(np.floor(v * 2. ** e * full), -full, full - 1).astype(np.int64) & 2 * full - 1).astype(np.uint64); u = np.uint64
            a, b, c, d = (lambda i, q: (i >> u(8), q >> u(8), i & u(255), q & u(255)))(m(z[:, 0].real), m(z[:, 0].imag)) if wide else (m(z[:, 0].real), m(z[:, 0].imag), m(z[:, 1].real), m(z[:, 1].imag))
            w[1:1 + len(z)] = e.astype(u) << u(32) | a << u(24) | b << u(16) | c << u(8) | d
        bits = (w[:, None] >> np.arange(35, -1, -1, dtype=np.uint64) & np.uint64(1)).astype(np.uint8).ravel(); return np.packbits(np.append(bits, np.zeros(28, np.uint8))).tobytes()
    def run(self, feed):
        t0 = time.monotonic(); k = 0
        while True:
            self.obey(); fs = IQ_RATE[self.span]; st = bytearray(151); st[16] = SPANS.index(self.span) | self.mode << 6; st[44] = self.voice; st[116:120] = st[124:128] = self.freq.to_bytes(4, "big"); st[128:132] = int(self.centre() - self.span // 2).to_bytes(4, "big"); k += 1; st[94] = k & 255
            if self.iq:
                b = bytearray(1184); b[4:155] = st; b[160:164] = b"IQ30"; b[-16:] = stream.TAIL; out = bytes(b); wide = self.span <= 100000; per = 376 if wide else 752; dt = 1 / 60
                if fs > 320000: z = self.signal(5120, fs); out += b"".join(self.frame(z[i:i + per], wide, i + per < 5120) for i in range(0, 5120, per)); self.rest = np.zeros(0)
                else: m = round(fs * dt); dt = m / fs; z = np.concatenate([self.rest, self.signal(m, fs)]); n = len(z) // per; out += b"".join(self.frame(z[i * per:i * per + per], wide) for i in range(n)); self.rest = z[n * per:]
            else:
                dt = 1 / 30; n = min(int(1 / self.span * POINTS * fs), 4096); z = self.signal(n, fs); m = 1024 * 4; s = np.fft.fftshift(np.fft.fft(z * np.hanning(n), m)) / n * 2; v = 20 * np.log10(np.abs(s) + 1e-9)
                f = (np.arange(850) - 425) * self.span / POINTS; x = np.interp(f, (np.arange(m) - m / 2) * fs / m, v); b = bytearray(4096); b[:850] = (255 - np.clip((x + 100) * COUNTS_PER_DB + 40, 1, 255)).astype(np.uint8).tobytes(); b[2916:3067] = st; b[-16:] = stream.TAIL; out = bytes(b)
            feed(out); self.t += dt; late = time.monotonic() - t0 - self.t; t0 += max(0, late - .1); time.sleep(max(.002, -late))


def main():
    global COUNTS_PER_DB
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--file"); p.add_argument("--bytes", type=float, default=843750, help="speed of --file, bytes/s"); p.add_argument("--sim", action="store_true"); p.add_argument("--iq", action="store_true"); p.add_argument("--cat"); p.add_argument("--view-only", action="store_true"); p.add_argument("--record")
    p.add_argument("--counts-per-db", type=float, default=COUNTS_PER_DB)
    p.add_argument("--share-cat", nargs="?", const="~/.cache/ft710-cat", metavar="PATH", help="CAT port for other programs, with new commands for the screen and the keys (see catport.py); without PATH, ~/.cache/ft710-cat"); p.add_argument("--bridge", action="store_true", help="start with the bridge for SDR programs on (see bridge.py)"); p.add_argument("--reader", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "reader.py"), help=argparse.SUPPRESS); p.add_argument("--lib", default="", help="path of libft4222.so")
    a = p.parse_args(); a.settings = True; sys.setswitchinterval(.001); COUNTS_PER_DB = a.counts_per_db; signal.signal(signal.SIGINT, signal.SIG_DFL); app = QApplication(sys.argv[:1]); app.setDesktopFileName("ft710-viewer"); m = Main(a); m.resize(1600, 900); g = m.keep.value("window"); g and m.restoreGeometry(g); m.show(); sys.exit(app.exec())


if __name__ == "__main__": main()
