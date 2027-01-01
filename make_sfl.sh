# usage: make_sfl.sh IMAGE.bin (FPGA) : FPGA and DISPLAY update files -> out/sfl/, checked with the rules of the radio's own updater, then
# decoded again and compared. Copies nothing to a card or a radio. Never commit or share the result (it contains Yaesu's firmware).
set -e; cd "$(dirname "$0")"; . ./env.sh; mkdir -p out/sfl/orig out/sfl/t; O=out/sfl; T=upstream/tools; python3 -c "import zipfile,sys; [open('$O/orig/'+n.split('/')[-1],'wb').write(z.read(n)) for z in [zipfile.ZipFile(sys.argv[1])] for n in z.namelist() if n.endswith('.SFL')]" upstream/Firmware/*.zip
S=FT-710_SDR_V0193.SFL; D=FT-710_DISPLAY_V019A.SFL; rm -f $O/FT-710_*.SFL      # SOFT VERSION shows 01-9A for the DISPLAY; the FPGA still says 01-04
python3 -I $T/sfl_encode.py --header-from $O/orig/FT-710_SDR_V0104.SFL "$1" $O/$S
python3 -I $T/sfl_encode.py --header-from $O/orig/FT-710_DISPLAY_V0108.SFL out/display/display_iq.bin $O/$D
# the encoder must give back Yaesu's own files from the unmodified images
python3 -I $T/sfl_encode.py --header-from $O/orig/FT-710_SDR_V0104.SFL upstream/build/FT-710_SDR_V0104.bin $O/t/FT-710_SDR_V0104.SFL; cmp $O/t/FT-710_SDR_V0104.SFL $O/orig/FT-710_SDR_V0104.SFL && echo "FPGA: Yaesu's file rebuilt byte for byte"
python3 -I $T/sfl_encode.py --header-from $O/orig/FT-710_DISPLAY_V0108.SFL upstream/build/FT-710_DISPLAY_V0108.bin $O/t/FT-710_DISPLAY_V0108.SFL; cmp $O/t/FT-710_DISPLAY_V0108.SFL $O/orig/FT-710_DISPLAY_V0108.SFL && echo "DISPLAY: Yaesu's file rebuilt byte for byte"
python3 -I $T/sfl_encode.py --check $O/$S $O/$D
python3 -I $T/sfl_decode.py $O/$S $O/t/$S >/dev/null; cmp $O/t/$S "$1" && echo "FPGA file decodes to $1"
python3 -I $T/sfl_decode.py $O/$D $O/t/$D >/dev/null; cmp $O/t/$D out/display/display_iq.bin && echo "DISPLAY file decodes to out/display/display_iq.bin"
rm -rf $O/t; ls -l $O; sha256sum $O/*.SFL
