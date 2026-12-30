# usage: fpga/test_samples.sh DIR : the 100/200 kHz streamer in the whole circuit at the real clock ratio, one run per mode; then fpga/check_samples.py decides.
# 104 ms: the streamer waits for the next trace frame, up to 67 ms. s1000 turns the mode off again after 90 ms
# X: clock shape, bits 11 and 10 of register 0x2E (8: low half stretched, 4: data later, 0: none)
set -e; cd "$(dirname "$0")/.."; . ./env.sh; S=upstream/build/sdr; mkdir -p out/r11
CFG="w0003E63D w0004E519 w000A0004 w00152000 w00180098 w00199680 w002000D5 w00219F80 w00220014 w00238000 w00240317 w00260610 w00278044"
[ -n "$NOBUILD" ] || bash fpga/build_sim.sh obj_mr $1/netlist.json $1/x.v "+define+IDDR_DDR +define+MMCM_FRAC"
r() { echo "$1;14003000;6000;${N:-13000000};0;w0022$2 w002E$3 $4"; }
PAR=${PAR:-4} $S/vl/obj_mr/Vft710_sdr out/r11/ "$CFG" "$(r s50 0032 7${X:-8}01)" "$(r s100 0064 7${X:-8}01)" "$(r s200 00C8 3${X:-8}01)" "$(r s1000 03E8 3${X:-8}01 "z10400 w002E0001")"
python3 fpga/check_samples.py s50 s100 s200 s1000; echo ALL11
