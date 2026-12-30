# usage: fpga/decode.sh IMAGE.bin OUTDIR : image -> FASM -> netlist -> Verilog, with the upstream decoder
set -e; cd "$(dirname "$0")/.."; . ./env.sh; mkdir -p $2
python3 -I upstream/tools/xbit_parse.py $1 | grep "CRC write"
python3 upstream/tools/xc7_fasm.py fasm $1 $2/x.fasm --unknown $2/unknown.txt | tail -3
python3 upstream/tools/xc7_netlist.py build $2/x.fasm $2/netlist.json | tail -2
python3 -I upstream/tools/xc7_netlist_verilog.py verilog $2/netlist.json $2/x.v 2>&1 | tail -2
cmp $2/unknown.txt upstream/build/sdr/unknown_bits.txt && echo "unexplained bits: same as the original"
