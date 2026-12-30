"""Test of display/remote.c on the radio (display 01-93): keys, touches and knobs from the PC, looking at what CAT says after each. With --write it presses things; without it, it only asks
whether the radio takes orders. Everything it changes, it changes back. It presses nothing that transmits. Take the antenna off all the same, and close the viewer.
    test_panel.py [--write] [--photos FOLDER] [--lib libft4222.so]     --photos: a picture of the screen after each step, from a capture card at /dev/video0"""
import argparse, os, subprocess, sys, threading, time, glob
os.environ["QT_QPA_PLATFORM"] = "offscreen"; H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + "/../viewer"); import viewer as V, stream, remote
p = argparse.ArgumentParser(); p.add_argument("--write", action="store_true"); p.add_argument("--photos"); p.add_argument("--lib", default=""); a = p.parse_args()
cat = V.Cat(sorted(glob.glob(V.CAT_PORT))[0]); K = remote.KEYS; number = 0; last = [None, 0]
R = subprocess.Popen([sys.executable, H + "/../viewer/reader.py", a.lib], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
def read():
    u = stream.Units()
    while b := R.stdout.read(16384):
        for kind, f in u.feed(b):
            if kind != "fpga": q = f[192 if kind == "status" else 3104:]; last[:] = [q[:4] == b"RC01", int.from_bytes(q[4:8], "little")]
threading.Thread(target=read, daemon=True).start()
def say(t=.12, **k): R.stdin.write(remote.message(**{"number": number, **k})); R.stdin.flush(); time.sleep(t)
def photo(name):
    if a.photos: os.makedirs(a.photos, exist_ok=True); subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "v4l2", "-input_format", "mjpeg", "-video_size", "1920x1080", "-i", "/dev/video0", "-frames:v", "8", "-update", "1", "%s/%s.jpg" % (a.photos, name)])
def key(n, t=.12): say(t, key=K[n]); say(.5)
def touch(x, y, t=.12): say(t, x=x, y=y, down=1); say(.5)
def turn(k, n): global number; number = number + 1 & 255; say(.12, knob=k, steps=n); say(.4)
ASK = ("FA;", "NB0;", "RA0;", "NA0;", "TX;"); state = lambda: {q: cat.ask(q) for q in ASK}
try:
    time.sleep(1.5); s0 = state(); print("before:", s0, "| the radio takes orders:", last[0], "| messages so far", last[1])
    if not last[0] or s0["TX;"] != "0" or None in s0.values(): raise SystemExit("not the state expected: nothing pressed")
    if not a.write: raise SystemExit("nothing pressed: use --write")
    n0 = last[1]; say(.5); print("messages accepted in half a second:", last[1] - n0); photo("0_before"); bad = []
    def step(name, do, undo, q=None):
        do(); s = state(); photo(name.replace(" ", "_")); changed = {k: (s0[k], v) for k, v in s.items() if v != s0[k]}; undo(); s = state(); back = s == s0; ok = back and s["TX;"] == "0" and (q is None or q in changed)
        print("%-24s %s: changed %s; back as before: %s" % (name, "ok" if ok else "WRONG", changed or "nothing in CAT", back)); ok or bad.append(name)
        if s["TX;"] != "0": raise SystemExit("transmitting")
    step("key NB", lambda: key("NB"), lambda: key("NB"), "NB0;"); step("key NAR", lambda: key("NAR"), lambda: key("NAR"), "NA0;")
    step("dial 5 steps", lambda: turn(1, 5), lambda: turn(1, -5), "FA;"); step("menu with FUNC", lambda: key("FUNC"), lambda: key("FUNC")); step("touch on SPAN", lambda: touch(600, 450), lambda: touch(600, 450))
    say(1.3, key=K["NB"]); say(.5); photo("long_NB"); print("after a long NB (its level, on the screen): the same in CAT:", state() == s0)
    print("WRONG: %s" % bad if bad else "panel correct"); print("after :", state())
finally:
    try: say(.2)
    except OSError: pass
    R.terminate()
