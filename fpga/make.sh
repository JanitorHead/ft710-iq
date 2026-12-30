# usage: fpga/make.sh DIR: map fpga/stream.v, add it to the image, decode the result and compare it with the original circuit
set -e; cd "$(dirname "$0")/.."; . ./env.sh; mkdir -p $1
yosys -q -p "read_verilog -icells fpga/stream.v; synth -flatten -top stream -run begin:fine; opt -fast -full; techmap; opt -fast; dfflegalize -cell \$_DFF_P_ 01 -cell \$_DFFE_PP_ 01; abc -lut 6; opt_clean; write_json $1/stream.json"
python3 fpga/graft.py $1/iq.bin $1/stream.json 2>&1 | grep -v "^SLICE" | cut -c1-400
