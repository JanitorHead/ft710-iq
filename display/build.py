"""Compile relay.c, remote.c, screen.c and file.c for the end of the DISPLAY image and add it -> out/display/display_iq.bin. Writes nothing to a radio.
usage: build.py [--image DISPLAY.bin] [--at ADDRESS]
--image: a decoded DISPLAY image that already carries somebody else's changes. The relay goes after it. It stops if that image has changed one of our five hooks.
--at: another address, for an image that keeps variables after its end (build.py cannot see those: ask its author).
The image ends at 0x2042BC0F; reset_in_ram copies flash to RAM up to 0x2043FFFF whatever the image length, and the only stacks there
start at 0x2044C000 (0x2044BD80 for main), so code right after the image is loaded with it and nothing else uses that RAM."""
import argparse, os, struct, subprocess, sys
p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--image", default="upstream/build/FT-710_DISPLAY_V0108.bin"); p.add_argument("--at", type=lambda x: int(x, 0)); a = p.parse_args()
IMG = a.image; LINK = 0x20100000; END = LINK + os.path.getsize(IMG); BASE = a.at or -(-END // 16) * 16; assert END <= BASE < 0x2043C000 and BASE % 16 == 0, "--at: a multiple of 16 after the image and below 0x2043C000, where screen.c works"
os.makedirs("out/display", exist_ok=True); o = "out/display/"
open(o + "l.ld", "w").write("ENTRY(on_sdr_frame) SECTIONS { . = 0x%X; .text : { KEEP(*(.text.tab)) *(.text*) *(.rodata*) } /DISCARD/ : { *(.ARM*) *(.comment) *(.note*) } }" % BASE)
subprocess.check_call([sys.executable, "-m", "ziglang", "cc", "-target", "arm-freestanding-eabi", "-mcpu=cortex_a9-neon-vfp3-vfp3d16-fp16", "-mfloat-abi=soft", "-fno-vectorize", "-fno-slp-vectorize", "-marm", "-Os", "-fomit-frame-pointer", "-ffreestanding", "-fno-builtin", "-mno-unaligned-access", "-fno-sanitize=all", "-nostdlib", "-T", o + "l.ld", "-Wl,--entry=on_sdr_frame", "-Wl,--no-gc-sections", "-o", o + "relay.elf", "display/relay.c", "display/remote.c", "display/screen.c", "display/file.c"])
e = open(o + "relay.elf", "rb").read(); shoff, = struct.unpack_from("<I", e, 32); n, si = struct.unpack_from("<HH", e, 48); sec = [struct.unpack_from("<10I", e, shoff + 40 * i) for i in range(n)]
name = lambda s: e[sec[si][4] + s[0]:].split(b"\0")[0]; t = next(s for s in sec if name(s) == b".text"); open(o + "relay.bin", "wb").write(e[t[4]:t[4] + t[5]])
syms = dict(zip(("on_sdr_frame", "on_pc_frame", "on_task", "on_sdr_rearm", "on_drawn"), struct.unpack_from("<5I", e, t[4])))     # table at the start of .text
assert not [s for s in sec if s[2] & 2 and s[5] and name(s) != b".text"], "data outside .text"
b = lambda at, to, op: struct.pack("<I", op << 24 | ((to - at - 8) >> 2) & 0xFFFFFF)
patch = {0x20133120: b(0x20133120, syms["on_sdr_frame"], 0xEB), 0x201121A4: b(0x201121A4, syms["on_pc_frame"], 0xEA), 0x20112300: b(0x20112300, syms["on_task"], 0xEB), 0x2013313C: b(0x2013313C, syms["on_sdr_rearm"], 0xEA), 0x2013056C: b(0x2013056C, syms["on_drawn"], 0xEB)}
img = bytearray(open(IMG, "rb").read()); img += bytes(BASE - END); img += e[t[4]:t[4] + t[5]]; img += bytes(-len(img) % 16); assert LINK + len(img) <= 0x2043C000, "no room left"
for a, (f, op) in {0x20133120: (0x201342EC, 0xEB), 0x201121A4: (0x20112158, 0xEA), 0x20112300: (0x20150740, 0xEB), 0x2013313C: (0x20137D84, 0xEA), 0x2013056C: (0x201525F8, 0xEB)}.items(): assert img[a - LINK:][:4] == b(a, f, op), "0x%X is already changed in this image: the two modifications want the same hook" % a
for a, v in patch.items(): img[a - LINK:a - LINK + 4] = v
assert img[0x65564:0x65568] == bytes.fromhex("00010000"), "stack size not where expected"; img[0x65565] = 4                   # task_spi_slave: 1,024 bytes of stack instead of 256, for hook 3
assert img[0x65A3C:0x65A42] == bytes.fromhex("010820230629"), "version and date not where expected"; img[0x65A3D] = 0x9A      # SOFT VERSION shows 01-9A: only displayed
open(o + "display_iq.bin", "wb").write(img)
open(o + "patch.txt", "w").write("".join("%08X %s\n" % (a, v.hex()) for a, v in patch.items())); print("relay, remote, screen and file: %d bytes at 0x%X; patched words: %s" % (t[5], BASE, {hex(a): v.hex() for a, v in patch.items()}))
