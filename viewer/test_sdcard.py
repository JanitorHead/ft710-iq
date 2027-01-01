"""Sending a file to the SD card, against a model of the radio: one answer in five missing, a radio without display/file.c, a full card, a card that gives back something else."""
import os, random, struct, sdcard

def run(size=50001, answers=True, error=(0, 0)):
    t = [0.]; rnd = random.Random(1); data = rnd.randbytes(size); s = sdcard.Sender("FT-710_TEST_V0001.SFL", data, lambda: t[0]); got = b""; done = mode = bad = 0; whole = None; left = b""
    while not s.over and t[0] < 60:
        t[0] += .02; o = left + s.out(16384); left = o[-40000:]; i = o.rfind(b"FILE", 0, len(o) - 16403)
        if not s.command: mode = 2
        elif i >= 0:
            f = o[i:i + 16404]; w, arg = struct.unpack("<2I", f[4:12]); command, number, n = w & 255, w >> 8 & 255, w >> 16
            if sdcard.sums(f[4:12] + f[20:]) == struct.unpack("<2I", f[12:20]) and number != done:
                done = number; d = f[20:20 + n]; bad = error[1] if command == error[0] else 0
                if command == 1: assert d == b"FT-710_TEST_V0001.SFL" and arg == size
                if command == 2: assert arg == len(got); got += d
                if command == 3: whole = sdcard.sums(got) == struct.unpack("<2I", d)
                if command == 5: mode = 0
        b = bytearray(4096)
        if answers and rnd.random() > .2: b[3104:3120] = b"RC03" + bytes(4) + struct.pack("<3BxI", done, bad, mode, len(got))
        s.feed("block", bytes(b))
    return s.error, got == data and whole, t[0]

for size in (1, 16384, 50001, 5000000): assert run(size)[:2] == (None, True), size
e, ok, t = run(answers=False); assert "01-95" in e and t < 3
assert run(error=(2, 4))[0] == sdcard.ERRORS[4] and run(error=(3, 5))[0] == sdcard.ERRORS[5]
print("files: all correct")
