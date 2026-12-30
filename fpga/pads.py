"""Which pads differ between out/r7/o_* and g_*, and since when."""
import re
names=re.findall(r"X\((\w+)\)",open("upstream/build/sdr/vl/obj_so/outs.h").read())+["X42Y80/A5FF","X42Y79/AFF","X1Y68/BFF","X5Y59/BFF","X1Y36/ALUT"]
for n in ("rx50","tx50"):
    a,b=([l.split() for l in open("out/r7/"+p+n+".frames") if "PADS" in l] for p in ("o_","g_")); d={}
    for x,y in zip(a,b):
        for i,(u,v) in enumerate(zip(x[2:],y[2:])):
            if u!=v: d.setdefault(names[i],int(x[0]))
    print(n,"compared",min(len(a),len(b)),"points,",len(names),"pads; different since clock:",d or "none")
