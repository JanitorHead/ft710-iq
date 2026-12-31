"""A client of TCI, the open protocol (ExpertSDR3/TCI: text over a WebSocket) with which Station Master Pro, Thetis, ExpertSDR and others tell where their dial is, and let it be moved.

Of the whole protocol, only the frequency of the first receiver. It looks for the program on this computer while on, and again if it closes."""
import base64, os, socket, struct, threading, time
PORTS = (40001, 50001)

class Tci:
    def __init__(self, heard):
        """heard(frequency): the program is tuned there; heard(0): connected; heard(-1): no longer. From a thread."""
        self.heard = heard; self.on = threading.Event(); self.alive = True; self.s = None; self.lock = threading.Lock(); threading.Thread(target=self.work, daemon=True).start()
    def enable(self, on):
        if on: self.on.set(); return
        self.on.clear(); s = self.s
        if s: self.shut(s)
    def shut(self, s):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass
    def close(self): self.alive = False; self.heard = lambda f: None; self.enable(False); self.on.set()
    def tune(self, f): self.send(1, b"vfo:0,0,%d;" % f)
    def send(self, kind, b):
        k = os.urandom(4); s = self.s
        try:
            with self.lock: s and s.sendall(bytes((0x80 | kind, 0x80 | len(b))) + k + bytes(c ^ k[i & 3] for i, c in enumerate(b)))
        except OSError: pass                                    # listen() sees it too
    def work(self):
        while self.alive:
            self.on.wait()
            for port in PORTS:
                try:
                    with socket.create_connection(("127.0.0.1", port), 1) as s, s.makefile("rb") as f:
                        s.sendall(b"GET / HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (port, base64.b64encode(os.urandom(16))))
                        if b" 101 " not in f.readline(999): continue
                        while f.readline(9999).strip(): pass
                        s.settimeout(None); self.s = s
                        if self.on.is_set(): self.listen(f)
                except (OSError, struct.error): pass
                finally:
                    if self.s: self.s = None; self.heard(-1)
            time.sleep(1)
    def listen(self, f):
        ready = False
        while len(h := f.read(2)) == 2:
            n = h[1] & 127; n = struct.unpack(">H", f.read(2))[0] if n == 126 else struct.unpack(">Q", f.read(8))[0] if n == 127 else n; b = f.read(n)
            if h[0] & 15 == 8: return
            if h[0] & 15 == 9: self.send(10, b[:125])
            if h[0] & 15 != 1: continue
            for m in b.decode(errors="replace").lower().split(";"):
                name, _, v = m.strip().partition(":"); v = v.split(",")
                if name == "ready" and not ready: ready = True; self.heard(0)
                elif name == "vfo" and ready and v[:2] == ["0", "0"] and v[-1].isdigit(): self.heard(int(v[-1]))
