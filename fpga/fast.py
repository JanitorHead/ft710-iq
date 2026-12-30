"""usage: fpga/fast.py IN.json OUT.json M : scope link 2^M times faster (M = 1..3) by LUT contents only.
The frame counter keeps its low M bits at 0 and steps by 2^M; the only decode that wants those bits at 1 stops looking at them."""
import json,sys
S14,S15="SLICE_X14Y50/","SLICE_X15Y50/CLUT"
def patches(C,m):
    p={S14+"ALUT":0x0000000033333333}                                  # O6 = S0 = 0, O5 = DI0 = ~wrap: bit 0 stays 0, carry out 1
    if m>1: p[S14+"BLUT"]=0x00FF00FF00FF00FF                            # S1 = ~wrap: bit 1 stays 0, carry passes
    if m>2: p[S14+"CLUT"]=0x00000000FFFFFFFF
    old=int(C[S15]["params"]["INIT"]); low=[0,5,3][:m]; mask=sum(1<<b for b in low)   # I0=c0 I5=c1 I3=c2
    p[S15]=sum((old>>(i|mask)&1)<<i for i in range(64))
    n="SLICE_X15Y48/ALUT"                                               # event at c = 481 (c0 = 1): take c0 = 0
    old=int(C[n]["params"]["INIT"]); p[n]=sum((old>>(i|16)&1)<<i for i in range(64))
    return p
if __name__=="__main__":
    j=json.load(open(sys.argv[1])); C={c["name"]:c for c in j["cells"]}
    for n,v in patches(C,int(sys.argv[3])).items(): print(n,"%016x -> %016x"%(int(C[n]["params"]["INIT"]),v)); C[n]["params"]["INIT"]=v
    json.dump(j,open(sys.argv[2],"w"))
