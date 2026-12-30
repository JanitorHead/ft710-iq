"""The viewer against a real frame of the radio and the CAT answers of that moment.

STATUS is bytes 0..121 of the status block as they came out of the FT4222. The missing ones are filled in with what the radio said by
CAT: FD000 = 7,081,000 (dial) and FD001 = 7,042,088 (start of the scope in CURSOR); SS05 = 50 kHz, MD0 = LSB."""
import os, sys; os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); V = __import__("viewer")
STATUS = bytes.fromhex(
    "0007100000000008e88105000140000045290bb8000000008096009609920000"
    "0046500001030507090aff0e000100f400070810002020202020202020202020"
    "2000000000000100f70007074200202020202020202020202020000000005d00"
    "0000000000000080001e0000000000003a0005dc006c0c28006c")
def frame(b16=None, **u32):
    s = bytearray(STATUS.ljust(151, b"\0")); s[124:128] = (7081000).to_bytes(4, "big"); s[128:132] = (7042088).to_bytes(4, "big")
    if b16 is not None: s[16] = b16
    return V.Frame(bytes(s), bytes(850))
f = frame(); assert (f.freq, f.span, f.scope_mode, f.mode, f.tx) == (7081000, 50000, 1, "LSB", False), vars(f)
f0, df = f.axis(); assert f.centre == 7067088 and abs(f0 + 425 * df - 7067088) < 1e-6 and abs(5000 / df - 79) < .2      # 5 kHz = 79 points, measured
assert frame(0x05).centre == 7081000                       # CENTER: the dial
assert frame(0x85).centre == 7067088 and frame(0x85).scope_mode == 2      # FIX: start + half a span
assert frame(0x49).span == 1000000 and frame(0x40).span == 1000
print("status correct: 7.081.000 LSB, 50 kHz, CURSOR, centre 7.067.088")
