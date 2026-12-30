"""Probes in fixed order: I[0..31], Q[0..31], ring write strobe, N14, T18, R18 (what drives the pad in the netlist $NETLIST), then the other bidirectional pads."""
import json, os
R18, = (n["drivers"][0] for n in json.load(open(os.environ["NETLIST"]))["nets"].values() if "IOB_X0Y36.O" in n["sinks"])
LI = ["X1Y26", "X0Y34", "X1Y34", "X2Y26"]; LQ = ["X1Y36", "X2Y34", "X1Y24", "X0Y48"]; up = lambda s: s[:3] + str(int(s[3:]) + 1); o = []
for L in (LI, LQ):
    for n in range(32):
        s, b = L[n // 9], n % 9; o.append("RAMB18_%s.%s" % (s if b == 8 or not b & 1 else up(s), "DIPADIP0" if b == 8 else "DIADI%d" % (b >> 1)))
print("\n".join(o + ["SLICE_X5Y124/AFF.Q", "SLICE_X12Y48/AFF.Q", "SLICE_X5Y50/AFF.Q", R18, "SLICE_X42Y80/A5FF.Q", "SLICE_X42Y79/AFF.Q", "SLICE_X1Y68/BFF.Q", "SLICE_X5Y59/BFF.Q", "SLICE_X1Y36/ALUT.O", "SLICE_X4Y62/CFF.Q"]))
