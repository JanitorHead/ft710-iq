# usage: fpga/bench.sh [PERIOD] : stream.v on its bench in every pin timing, both speeds; PERIOD = 125 MHz / samples per second
cd "$(dirname "$0")/.."; . ./env.sh; mkdir -p out; iverilog -g2012 -o out/tb13.vvp fpga/tb_stream.v fpga/stream.v || exit 1
for a in "tu=1 cl=0 dl=0" "tu=1 cl=1 dl=0" "tu=1 cl=0 dl=1" "tu=1 cl=1 dl=1" "tu=0 cl=0 dl=0" "tu=0 cl=1 dl=0"; do
  set -- $a; rm -f out/tb_stream.txt out/tb_truth.txt; echo "== $a"; vvp -n out/tb13.vvp +per=${PER:-400} +$1 +$2 +$3 +wd=${WD:-0} | grep short; python3 fpga/tb_stream.py | cut -c1-260; done
