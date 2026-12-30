"""A CAT port for other programs, next to the viewer. What Yaesu's CAT has goes to the radio as it is, and its answers come back. These are new, for what it does not have
(display/remote.c in the radio). x is 000..799 and y 000..479, from the top left corner of the radio's screen:
  XPxxxyyy;  touch and let go       XLxxxyyy;  long touch            XDxxxyyy;  put the finger down, or move it       XU;  lift it
  XKNAME;    press a front key      XHNAME;    hold it down 1.2 s    NAME: FUNC BAND MODE QMB AB VM MV SPLIT DSP STEP FINE NAR NB DNR CLAR ZIN
  XNk+nn;    turn knob k (1 dial, 2 FUNC, 3 STEP) nn steps, + or -   XR;  answers XR1; if the radio takes these orders, XR0; if not
Anything wrong answers ?; as the radio does."""
import os, pty, re, threading, tty
import remote
LONG = 1.2

class Port:
    def __init__(self, path, send, order, ready):
        """path: where the port appears. send(text): to the radio. order(states): to the panel, a list of states for panel.Hand. ready(): does the radio take them?"""
        self.path = os.path.expanduser(path); self.send, self.order, self.ready = send, order, ready; self.m, self.s = pty.openpty(); tty.setraw(self.s)       # the slave stays open: programs may come and go
        os.set_blocking(self.m, False); os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True); tmp = self.path + ".new"; os.path.lexists(tmp) and os.remove(tmp); os.symlink(os.ttyname(self.s), tmp); os.replace(tmp, self.path)
        self.alive = True; threading.Thread(target=self.run, daemon=True).start()
    def answer(self, b):
        """From the radio, or from here, to the program."""
        try: os.write(self.m, b)
        except OSError: pass                                    # nobody reads it
    def run(self):
        import select; b = b""
        while self.alive:
            if not select.select([self.m], [], [], .2)[0]: continue
            try: b += os.read(self.m, 4096)
            except OSError: return
            *whole, b = b.split(b";"); b = b[-200:]
            for c in whole: self.command(c.decode("ascii", "replace").strip())
    def command(self, c):
        if c[:1].upper() != "X" or c[:2].upper() == "XT": self.send(c + ";"); return       # XT is Yaesu's
        try: s = self.states(c.upper())
        except ValueError: self.answer(b"?;"); return
        if s is None: self.answer(b"XR%d;" % bool(self.ready()))
        elif self.ready(): self.order(s)
        else: self.answer(b"?;")
    def states(self, c):
        if c == "XR": return None
        if c == "XU": return [{}]
        if m := re.fullmatch(r"X([PLD])(\d{3})(\d{3})", c):
            x, y = int(m[2]), int(m[3])
            if x < 800 and y < 480: d = dict(x=x, y=y, down=1); return [d] if m[1] == "D" else [{**d, "hold": LONG} if m[1] == "L" else d, {}]
        if (m := re.fullmatch(r"X([KH])([A-Z]+)", c)) and m[2] in remote.KEYS: d = dict(key=remote.KEYS[m[2]]); return [{**d, "hold": LONG} if m[1] == "H" else d, {}]
        if m := re.fullmatch(r"XN([123])([+-]\d\d)", c): return [dict(knob=int(m[1]), steps=int(m[2]))]
        raise ValueError(c)
    def close(self):
        self.alive = False
        try: os.readlink(self.path) == os.ttyname(self.s) and os.remove(self.path)
        except OSError: pass
