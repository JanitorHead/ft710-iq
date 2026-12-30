# usage: display/test_timing.sh (a few minutes): build the relay and run the DISPLAY's real firmware with it, FPGA, PC and MAIN attached (display/timed.py)
set -e; P=tools/venv/bin/python; O=out/display; $P display/build.py; [ -s $O/status.bin ] || { echo "$O/status.bin missing: the 151 status bytes (2916..3066) of any frame the radio sent"; exit 1; }
L="lost_byte lost_bytes lost_at_off normal turbo slow_link slow_memory late overrun off_and_on pc_stops_reading remote"
opt() { case $1 in lost_byte) echo --mode slow --cut 1 1;; lost_bytes) echo --cut 1 37 --race .08;; lost_at_off) echo --mode slow --off 1.5 --cut 1.497 1;; normal) echo --mode normal;; turbo) echo --race .08;; slow_link) echo --mode slow --race .08;; slow_memory) echo --slow 600 --race .5;; late) echo --late 25;; overrun) echo --overrun 1.013;; off_and_on) echo --off 1.5 --race .08;; pc_stops_reading) echo --nopc 1 2.2;; remote) echo --remote --mode slow;; esac; }
export P O; export -f opt; printf "%s\n" $L | xargs -P ${JOBS:-2} -I{} bash -c '$P display/timed.py $O/display_iq.bin ${T:-4} $O/t_{}.bin 4 $(opt {}) > $O/t_{}.txt 2>&1 || echo "{} FAILED"'
for n in $L; do echo "== $n"; sed 1d $O/t_$n.txt; done; rm -f $O/t_*.bin
python3 -I upstream/tools/protected_check.py upstream/docs/baselines/DISPLAY_V0108_protected.json upstream/build/FT-710_DISPLAY_V0108.bin $O/display_iq.bin
