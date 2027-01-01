# usage: display/test_timing.sh (a few minutes; JOBS=5 for as many at a time): build the relay and run the DISPLAY's real firmware with it, FPGA, PC and MAIN attached (display/timed.py)
set -e; P=tools/venv/bin/python; O=out/display; $P display/build.py; [ -s $O/status.bin ] || { echo "$O/status.bin missing: the 151 status bytes (2916..3066) of any frame the radio sent"; exit 1; }
# the long ones first, so that none is left alone at the end
L="file_dies screen screen_busy screen_iq screen_cut file_good file_bad screen_slow lost_byte lost_bytes lost_at_off normal turbo slow_link slow_memory late overrun off_and_on pc_stops_reading remote"
opt() { case $1 in lost_byte) echo --mode slow --cut 1 1;; lost_bytes) echo --cut 1 37 --race .08;; lost_at_off) echo --mode slow --off 1.5 --cut 1.497 1;; normal) echo --mode normal;; turbo) echo --race .08;; slow_link) echo --mode slow --race .08;; slow_memory) echo --slow 600 --race .5;; late) echo --late 25;; overrun) echo --overrun 1.013;; off_and_on) echo --off 1.5 --race .08;; pc_stops_reading) echo --nopc 1 2.2;; remote) echo --remote --mode slow;;
  file_*) echo --mode normal --screen --burst --file ${1#file_};; screen) echo --mode normal --screen --burst;; screen_busy) echo --mode normal --screen --burst --slow 400;; screen_iq) echo --screen --burst --race .08;; screen_slow) echo --mode slow --screen;; screen_cut) echo --screen --burst --cut 6 37 --nopc 7 8;; esac; }
secs() { case $1 in screen*) echo 9;; file_dies) echo 11;; file_*) echo 7;; *) echo ${T:-4};; esac; }
rm -f $O/t_*; left=$L
for s in 4 5 6; do                                      # one start of twelve is no good, also with Yaesu's image: then the next one
  ( $P display/timed.py $O/display_iq.bin 6 $O/t_update.bin $s --mode normal --screen --burst --stale > $O/t_update.txt 2>&1 || echo "update FAILED" ) & u=$!; [ $s = 4 ] || grep -q "lost its way" $O/t_update.txt || kill $u
  for n in $left; do echo $n $(secs $n) $O/t_$n.bin $s $(opt $n); done | $P display/timed.py $O/display_iq.bin 0 - $s --cases $O --jobs ${JOBS:-2} || :; wait
  next=; for n in $left; do grep -q "lost its way" $O/t_$n.txt && next="$next $n"; done; left=$next; [ -n "$left" ] || break
done
for n in $L update; do echo "== $n"; cat $O/t_$n.txt; done; rm -f $O/t_*.bin
python3 -I upstream/tools/protected_check.py upstream/docs/baselines/DISPLAY_V0108_protected.json upstream/build/FT-710_DISPLAY_V0108.bin $O/display_iq.bin
