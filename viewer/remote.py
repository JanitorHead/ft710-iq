"""Messages for display/remote.c: the radio's screen, keys and knobs from the PC. What is pressed stays so while the message is repeated,
and so does what display/screen.c is asked for."""
import struct
KEYS = dict(NB=0x303, DNR=0x304, SPLIT=0x305, CLAR=0x306, ZIN=0x307, MV=0x308, VM=0x309, AB=0x30A, BAND=0x30B, MODE=0x30C, NAR=0x30D, QMB=0x30E, FUNC=0x30F, STEP=0x310, FINE=0x311, DSP=0x312)      # the radio takes no other
DIAL, FUNC, STEP = 1, 2, 3            # knobs

def message(x=0, y=0, down=0, key=0, knob=0, steps=0, number=0, look=0):
    """16 bytes. x 0..799, y 0..479; steps -127..127, done once for each new number. look: 18 bits for screen.c."""
    a = x | (look & 63) << 10 | y << 16 | (look >> 6 & 63) << 25 | bool(down) << 31; b = key | (look >> 12) << 10 | knob << 16 | (steps & 255) << 24; h = 0x811C9DC5
    for w in (a, b, number & 255): h = (h ^ w) * 0x01000193 & 0xFFFFFFFF; h ^= h >> 15
    return struct.pack("<4s3I", b"R710", a, b, number & 255 | (h & 0xFFFFFF) << 8)
