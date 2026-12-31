# usage: [PER=400] [WD=0] [OFFS=0] fpga/bench.sh : stream.v on its bench in every pin timing, both speeds; PER = 125 MHz / samples per second, WD = 1: 16 bits,
# OFFS: times the stream is stopped and started before. CASES: only those, with a comma between them. Each case takes a minute or more
cd "$(dirname "$0")/.."; . ./env.sh; mkdir -p out; iverilog -g2012 -o out/tb13.vvp fpga/tb_stream.v fpga/stream.v || exit 1
IFS=, read -ra all <<< "${CASES:-tu=1 cl=0 dl=0,tu=1 cl=1 dl=0,tu=1 cl=0 dl=1,tu=1 cl=1 dl=1,tu=0 cl=0 dl=0,tu=0 cl=1 dl=0}"
for a in "${all[@]}"; do
  set -- $a; rm -f out/tb_stream.txt out/tb_truth.txt; echo "== $a"; vvp -n out/tb13.vvp +per=${PER:-400} +$1 +$2 +$3 +wd=${WD:-0} +offs=${OFFS:-0} | grep short; python3 fpga/tb_stream.py | cut -c1-260; done
