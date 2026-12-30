# usage: fpga/test_update.sh DIR : Yaesu's own update sequence run on the original image and on the modified one (sim_update.cpp); block 576 = header at 0x480000
# cold: SDR_UPDATE low from the start. fast: after normal use with the x8 link on. The original image only runs with ORIG=1
set -e; cd "$(dirname "$0")/.."; . ./env.sh; S=upstream/build/sdr; mkdir -p out/r9; O=upstream/build/FT-710_SDR_V0104.bin; export V10=1 HALF=6
[ -n "$NOBUILD" ] || { MAINC=sim_update.cpp bash fpga/build_sim.sh obj_uo $S/netlist.json $S/ft710_sdr.v "+define+IDDR_DDR"
  MAINC=sim_update.cpp bash fpga/build_sim.sh obj_uv $1/netlist.json $1/x.v "+define+IDDR_DDR"; }
rm -f out/r9/mod_*.log; [ -z "$ORIG" ] || $S/vl/obj_uo/Vft710_sdr out/r9/orig_cold.log $O cold "0 535 576" &
$S/vl/obj_uv/Vft710_sdr out/r9/mod_cold.log $O cold "0 535 576" & $S/vl/obj_uv/Vft710_sdr out/r9/mod_fast.log $O fast "0" & wait || true
for f in out/r9/*.log; do echo "== $f"; cat $f; done; echo ALL9
