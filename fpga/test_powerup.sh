# usage: fpga/test_powerup.sh DIR : the image as it powers up (register 0x2E untouched) against the original, every pad on every clock (hashed), receive
# and transmit; and "back": fast mode on, then off again. PADS=1 adds a hash per pad (slower), for fpga/pads.py to say which one differs
set -e; cd "$(dirname "$0")/.."; . ./env.sh; S=upstream/build/sdr
CFG="w0003E63D w0004E519 w000A0004 w00152000 w00180098 w00199680 w002000D5 w00219F80 w00220014 w00238000 w00240317 w00260610 w00278044"
mkdir -p out/r7; [ -n "$NOBUILD" ] || { bash fpga/build_sim.sh obj_so $S/netlist.json $S/ft710_sdr.v "+define+IDDR_DDR"; bash fpga/build_sim.sh obj_mf $1/netlist.json $1/x.v "+define+IDDR_DDR"; }; rm -f out/r7/[og]_*
A="rx50;14003000;6000;1500000;0;w00220032"; B="tx50;14003000;6000;1500000;1;w00220032"
$S/vl/obj_so/Vft710_sdr out/r7/o_ "$CFG" "$A" "$B" & $S/vl/obj_mf/Vft710_sdr out/r7/g_ "$CFG" "$A" "$B" "back;14003000;6000;2600000;0;w00220032 w002E7001 z500 w002E0001" & wait
for m in rx50 tx50; do cmp out/r7/o_$m.frames out/r7/g_$m.frames && echo "$m: every pad of the original and the modified image equal on every clock"; done; [ -z "$PADS" ] || python3 fpga/pads.py; echo ALL8
