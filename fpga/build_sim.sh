# usage: fpga/build_sim.sh OBJ NETLIST.json NETLIST.v "VDEFS": model with sim_link.cpp
set -e; cd "$(dirname "$0")/.."; SIM=1; . ./env.sh; O=$1; D=upstream/build/sdr/vl/$O; mkdir -p $D out; NETLIST=$2 python3 fpga/${PROBES:-probes.py} > $D/probe_pins.txt; python3 fpga/outputs.py $3 > $D/outs.h
python3 -I upstream/tools/xc7_probe_netlist.py --declared --ports $D/probe_ports.h $2 $3 $D/probed.v $D/names @$D/probe_pins.txt | tail -1
NET=$PWD/$D/probed.v PROBE_W=${PW:-3} PROBE_PORTS=1 CFL="-O2 -march=native" MAIN=$PWD/fpga/${MAINC:-sim_link.cpp} OBJ=$O JOBS=${JOBS:-2} VDEFS="$4" upstream/hdl/sdr/sim/build_full.sh $PWD/upstream > out/$O.log 2>&1 || { grep -E "error" out/$O.log | head; exit 1; }
echo built $O
