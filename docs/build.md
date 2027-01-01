# Build and simulate

Only needed to change the FPGA or the display code. The viewer needs none of it. Linux; the FPGA steps take minutes and the simulations of the whole chip some 20 minutes each. The simulation of the display takes some three.

## Set up

1. Clone [Reid-n0rc/FT-710_Firmware](https://github.com/Reid-n0rc/FT-710_Firmware) into `upstream/`, commit `6552747`, and apply our patch there: `git -C upstream apply ../patches/upstream-build_full.patch`.
2. Put Yaesu's `FT-710_Firmware_updata_202402.zip` in `upstream/Firmware/`. It comes from the FT-710 page at [yaesu.com](https://www.yaesu.com).
3. [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) 2026-12-29 in `oss-cad-suite/`, and **Verilator 5.006** (Debian's package, unpacked) in `tools/v5006/`. Newer Verilators get this circuit wrong.
4. `. ./env.sh`, and in `upstream/`: `tools/bootstrap.sh --only inputs,decode` and `JOBS=6 tools/bootstrap.sh --only sdr`.
5. In `tools/venv`: `pip install capstone==5.0.9 unicorn==2.1.4 ziglang==0.17.1 numpy`.

## Commands

| What | Command |
|---|---|
| Test bench of `stream.v` | `bash fpga/bench.sh` |
| FPGA image | `bash fpga/make.sh out/v13`, then `SEEDS=10 JOBS=5 bash fpga/seeds.sh out/v13`, which keeps the best placement and audits it |
| Every sample, whole chip, real clock ratio | `bash fpga/test_samples.sh out/v13` |
| At power-up, every pin like the original | `bash fpga/test_powerup.sh out/v13` |
| Yaesu's updater on the modified image | `bash fpga/test_update.sh out/v13` |
| Display image and its timing tests, with files to the SD card | `bash display/test_timing.sh`. Some three minutes on five cores: one start of the radio serves for all the cases, and `display/fast.c` does in C the work the emulator spent its time on. It needs `out/display/status.bin`: the 151 status bytes of any frame of a radio |
| Display boot, original and modified | `tools/venv/bin/python display/test_boot.py 150 1 2` |
| Relay after somebody else's display image | `tools/venv/bin/python display/build.py --image THEIRS.bin` |
| Update files, checked with the rules of the radio's updater | `bash make_sfl.sh out/v13/iq.bin` |
| Patch without a byte of Yaesu's, and back | `python3 patch.py` |
| Viewer | `python3 viewer/test_stream.py`, `test_status.py`, `test_window.py`, `test_auto.py`, `test_panel.py`, `test_screen.py`, `test_sdcard.py`, `test_bridge.py` |

v13 must give SHA-256 `559b067d7f4cd593ce5999a0e95e4fbcfaa19d3602f289ad6f066feee66e5629` (seed 10); display 01-9A, `07679af30622b81c51b1933212e209758573c09c8b31423360364b6a87d1de59`.

## On a radio

| | Writes? |
|---|---|
| `radio/check.py`: versions, state, quality of the USB stream | no |
| `radio/test_widths.py`: each width measured | only with `--write`: register `0x2E` and the span. Gives them back |
| `radio/measure_db.py`: units of Yaesu's trace per dB | the scope's LEVEL. Gives it back |

## Files

| Folder | Contents |
|---|---|
| `viewer/` | viewer, USB reader, decoder, and their tests |
| `fpga/` | the circuit, its bench, the tools that graft it, the simulators of the whole chip |
| `display/` | the relay, the remote panel, the screen and files over USB, their build, and Yaesu's real firmware running in an emulator with FPGA, PC and MAIN around it |
| `radio/` | tools for a real radio |
| `patches/` | FPGA v13 and display 01-9A for `patch.py apply`, and a change our simulations need in Reid-n0rc's repository |

**Never commit** firmware, `.SFL` files, images or netlists. `.gitignore` and a check on every push help with that.
