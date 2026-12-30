<h1 align="center">ft710-iq</h1>

<p align="center"><b>Raw I/Q from the Yaesu FT-710's own receiver, over the USB cable it already has.</b><br>
No RF tap, no extra SDR, no soldering: a modified FPGA image, a small patch to the display firmware and a viewer for the PC.</p>

<p align="center">
<a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3fa9ff"></a>
<img alt="Status: proof of concept" src="https://img.shields.io/badge/status-proof%20of%20concept-ffb020">
<img alt="Radio: Yaesu FT-710" src="https://img.shields.io/badge/radio-Yaesu%20FT--710-8b9ab2">
<img alt="FPGA: Artix-7 XC7A50T" src="https://img.shields.io/badge/FPGA-Artix--7%20XC7A50T-8b9ab2">
<img alt="Built without Vivado" src="https://img.shields.io/badge/built%20without-Vivado-8b9ab2">
</p>

![Top: the scope on the radio's own screen. Bottom: the same signals at the same moment on the PC, computed from the I/Q stream](docs/img/hero.webp)

*A real recording at 7.3 MHz, at night, 50 kHz span. **Top:** the radio's own screen. **Bottom:** the same moment on the PC. The wavy lines are harmonics of the music on that station.*

> [!WARNING]
> **This is a proof of concept, tested on one radio.** The FPGA image has never been used to transmit. An FPGA image that does not start cannot be repaired from
> the SD card: it needs the radio opened and a JTAG adapter. Read [Flashing and risks](docs/flashing.md) before thinking of trying it.
> The [viewer](#the-viewer-works-with-a-stock-radio) works with an unmodified radio and none of this applies to it.

## What it looks like

Both halves of each picture come from **the same seconds of the same recording**: in this mode the radio sends Yaesu's scope data and the I/Q together.

### Zoom in: 13 times finer

A 100 kHz span, zoomed to 14 kHz. Where Yaesu's data has one point every 126 Hz, the I/Q shows the harmonics of a voice.

![Before: 126 Hz per point. After: 9.5 Hz per point](docs/img/zoom_bc100.webp)

### Music, note by note

A 50 kHz span, zoomed to 12 kHz.

![Before: 63 Hz per point. After: 9.5 Hz per point](docs/img/zoom_bcg50.webp)

### Four times faster

A second and a half of a 100 kHz span: 30 rows per second before, 120 after.

![Before: 30 rows per second. After: 120](docs/img/speed_bc100.webp)

### In the viewer

| | |
|:---:|:---:|
| ![FT8](docs/img/viewer_ft8_5.webp)<br>**FT8 on 7.074 MHz**, 5 kHz, 1.6 Hz per point | ![SSB](docs/img/viewer_ssb10.webp)<br>**An SSB QSO on 7.142 MHz**, 10 kHz |
| ![Broadcast](docs/img/viewer_bc50.webp)<br>**Broadcast stations**, 50 kHz, 77 rows/s | ![1 MHz](docs/img/viewer_w1000.webp)<br>**1 MHz at once**, in bursts |

**Where it does not matter much:** at spans of 10 kHz and below, Yaesu's own data is already fine and a good viewer is most of the difference. The gain is in wide spans, in
zooming into them, in speed, and in having real samples to work with. The radio's own screen does not change.

## What was achieved

| | Stock | This project | State |
|---|---|---|---|
| Data that reaches the PC | 791 points of an 8-bit picture | **raw I/Q samples**, plus Yaesu's trace | on the radio |
| Continuous I/Q | none | **100 kHz** (156,250 samples/s) | on the radio |
| Sample size | none | 16 bits to 50 kHz, 8 bits with shared exponent above | on the radio |
| Wider spans | none | 200 kHz to 1 MHz in bursts of 5,000 samples or more | on the radio |
| Finest detail at a 50 kHz span | 63 Hz | 0.6 Hz (the PC chooses) | on the radio |
| Waterfall | 30 rows/s | up to 120 rows/s | on the radio |
| FPGA to display link | 0.58 Mbit/s | **4.6 Mbit/s**, 8 times | on the radio |
| Display to PC link, as read | 1.4 Mbit/s | **6.75 Mbit/s** | on the radio, stock firmware too |
| **200 kHz continuous**, 16 bits at 100 kHz | none | FPGA v13 with display 01-92 | simulated, not flashed yet |

As far as we know, this is the first modified FPGA image running in an FT-710. We looked and found none; if you know of an earlier one, please open an issue.

## How it works

```mermaid
flowchart LR
  ADC[ADC] --> DDC["Yaesu's receiver<br/>and scope filter"]
  subgraph FPGA [FPGA: Artix-7]
    DDC --> FFT["Yaesu's FFT"]
    DDC --> S["<b>stream.v</b><br/>I/Q packer"]
    FFT --> L["scope link<br/><b>8 times faster</b>"]
    S --> L
  end
  L --> R["<b>relay.c</b><br/>display CPU, zero copy"]
  R --> U["FT4222<br/>USB bridge"]
  U --> V["<b>viewer.py</b><br/>or your program"]
```

1. **The samples were already there.** Right before Yaesu's scope FFT the FPGA holds clean I/Q, centred on the scope and filtered to its span.
2. **A new circuit was grafted into the finished bitstream.** 325 LUTs and 230 flip-flops, placed and routed in free cells and wires by our own tools on top of
   [Project X-Ray](https://github.com/f4pga/prjxray). No Vivado, no source code from Yaesu, and not one of its flip-flops removed.
3. **The link to the display runs 8 times faster** by changing the contents of five lookup tables.
4. **1 KB of C in the display firmware** passes the frames on to the USB bridge without copying them, while the radio's own screen keeps working.
5. **At power-up the radio is stock.** Every pin of the FPGA behaved like the original on every simulated clock. The stream is turned on by CAT and off by power-off.

The long version: [How it works](docs/how-it-works.md).

## The viewer works with a stock radio

One Python program: spectrum, waterfall, click to tune, wheel through the radio's spans, free zoom, and an automatic mode in which the radio's scope follows what you look at.
With stock firmware it shows Yaesu's scope data. With the modified firmware, tick **High resolution**.

```sh
git clone https://github.com/JanitorHead/ft710-iq && cd ft710-iq
python3 -m venv venv && venv/bin/pip install PySide6 numpy ft4222
venv/bin/python viewer/viewer.py --sim --iq      # no radio needed: a synthetic band
venv/bin/python viewer/viewer.py                 # the radio
```

- **On the radio,** set **SCU-LAN10** to ON in the menu, or the USB bridge does not appear.
- **Linux only** for now: the CAT port is opened with `termios`. Your user needs permission for the serial port (group `dialout` or `uucp`) and for the USB bridge:
  ```sh
  echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="0403", ATTR{idProduct}=="601c", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/70-ft710-scope.rules
  sudo udevadm control --reload && sudo udevadm trigger
  ```
- Only one program can read the scope at a time.
- All options: `viewer.py --help`. To add it to the applications menu: `PYTHON=$PWD/venv/bin/python viewer/install.sh`.

## For other projects

This is meant to be reused. MIT licence, take what helps.

| You make | Start here |
|---|---|
| A PC program that already shows the FT-710 scope | [Stream format](docs/stream-format.md): how to turn it on and decode it. [`viewer/stream.py`](viewer/stream.py) is a reference decoder of about 100 lines |
| Custom display firmware | [Merging with other firmware](docs/how-it-works.md#merging-with-other-firmware): `build.py --image` adds the relay after your image, and stops if both want the same hook |
| Something new in this FPGA, or in another Artix-7 | [`fpga/fabric.py`](fpga/fabric.py), [`fpga/graft.py`](fpga/graft.py) and [`fpga/audit.py`](fpga/audit.py): a router for free wires, a placer, and checks for what a netlist simulation cannot see |

## Status and what is next

- [x] FPGA v12 and display 01-91: continuous I/Q to 100 kHz, on the radio, no FPGA frame lost in the tests
- [x] FPGA v13 and display 01-92: 200 kHz continuous, recovery from lost bytes. All simulations pass
- [ ] v13 and 01-92 on the radio. **The patches will be published here after that**, not before
- [ ] Transmit test into a dummy load
- [ ] A bridge to the usual SDR programs
- [ ] The viewer on Windows and macOS

## Documentation

| | |
|---|---|
| [How it works](docs/how-it-works.md) | the signal path, the FPGA from the inside, the graft, the relay, limits |
| [Stream format](docs/stream-format.md) | register `0x2E`, frames, words, sample rates |
| [Flashing and risks](docs/flashing.md) | what can go wrong, what can be recovered and how |
| [Build and simulate](docs/build.md) | from Yaesu's download to an update file, and every test |
| [Engineering log](docs/log.md) | versions v7 to v13: what failed on the radio and why |

**No Yaesu firmware is here, original or modified.** Only our source code. You supply Yaesu's own update package.

## Credits

- **[Reid Crowe, N0RC](https://github.com/Reid-n0rc/FT-710_Firmware)** recovered the FPGA netlist and documented the firmware of this radio. The FPGA work here starts from that netlist and uses those tools.
- **[Nikolay Kha](https://github.com/Nikolay-Kha/ft710-internals)** published the first tool for the FT-710's update files.
- **[Project X-Ray](https://github.com/f4pga/prjxray)**, **[Yosys](https://github.com/YosysHQ/yosys)**, **[Verilator](https://github.com/verilator/verilator)** and **[Unicorn](https://www.unicorn-engine.org/)** made it possible without vendor tools.
- **[wfview](https://wfview.org)** showed how to read the FT4222 of these radios.

## License and disclaimer

[MIT](LICENSE). An independent project, not affiliated with or endorsed by Yaesu. Yaesu and FT-710 are trademarks of their owner. You are responsible for your radio and for
transmitting within your licence.
