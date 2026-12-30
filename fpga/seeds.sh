# usage: fpga/seeds.sh DIR: several placements of DIR/stream.json, keep the one with the most timing margin
cd "$(dirname "$0")/.."; . ./env.sh
for s in $(seq ${SEEDS:-10}); do echo $s; done | xargs -P ${JOBS:-2} -I{} sh -c "SEED={} STEPS=3000000 python3 fpga/graft.py $1/s{}.bin $1/stream.json > $1/s{}.log 2>&1"
for s in $(seq ${SEEDS:-10}); do echo "$s $(grep 'one clock' $1/s$s.log | cut -c1-150)"; done
best=$(for s in $(seq ${SEEDS:-10}); do echo "$(grep 'one clock' $1/s$s.log | sed 's/.*worst \([0-9.]*\).*/\1/') $s"; done | grep '^[0-9]' | sort -n | head -1 | cut -d' ' -f2)
[ -n "$best" ] || { tail -3 $1/s1.log; exit 1; }
cp $1/s$best.bin $1/iq.bin; cp $1/s$best.log $1/iq.log; echo "best: seed $best"; rm $1/s*.bin $1/s*.bin.features
bash fpga/decode.sh $1/iq.bin $1 2>&1 | grep -E "CRC|same|rror"; python3 fpga/compare_netlists.py upstream/build/sdr/netlist.json $1/netlist.json | cut -c1-600
python3 fpga/audit.py upstream/build/sdr/FT-710_SDR_V0104.fasm $1/x.fasm; sha256sum $1/iq.bin
