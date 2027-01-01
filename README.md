<h1 align="center">ft710-lab</h1>

<p align="center"><b>Experiments with the inside of the Yaesu FT-710: what this radio can do that its firmware does not offer.</b><br>
Raw I/Q over the USB cable it already has, its screen and keys from the PC, and commands its CAT lacks. No RF tap, no extra SDR, no soldering.</p>

<p align="center">
<a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3fa9ff"></a>
<img alt="Status: proof of concept" src="https://img.shields.io/badge/status-proof%20of%20concept-ffb020">
<img alt="Radio: Yaesu FT-710" src="https://img.shields.io/badge/radio-Yaesu%20FT--710-8b9ab2">
<img alt="FPGA: Artix-7 XC7A50T" src="https://img.shields.io/badge/FPGA-Artix--7%20XC7A50T-8b9ab2">
<img alt="Built without Vivado" src="https://img.shields.io/badge/built%20without-Vivado-8b9ab2">
</p>

![Left: Yaesu's scope data, a blur. Right: the same signals from the I/Q stream, every harmonic of a voice apart](docs/img/hero.webp)

*Real recordings at 7.3 MHz, at night. **Left:** the scope data Yaesu sends to the PC. **Right:** the I/Q from the modified FPGA. Same radio, same cable, same seconds, same colours.*

| Experiment | What you get | Needs |
|---|---|---|
| [Raw I/Q from the receiver](#what-it-looks-like) | the samples behind the scope, without gaps up to a 200 kHz span | modified FPGA and display |
| [The radio in SDR programs](#the-radio-in-sdr-programs) | SDR++ and others receive 192 kHz of it, as if it were a Hermes-Lite 2 | the above |
| [Screen, keys and knobs from the PC](#everything-yaesus-cat-leaves-out) | what CAT cannot reach, with the mouse or with new commands | modified display |
| [The radio's own screen over USB](#the-radios-screen-without-a-capture-card) | the real picture, dot by dot, without a capture card. **Slow:** 2 to 4 changes a second | modified display |
| [Update files over USB](#the-sd-card-stays-in-the-radio) | the PC puts them on the SD card inside the radio | modified display |
| [A viewer for the scope](#the-viewer-works-with-a-stock-radio) | the radio's spectrum on a big screen, click to tune | any FT-710 |
| [The way it was done](docs/how-it-works.md) | the signal path, the FPGA rebuilt with open tools, a boot emulator, the update files | nothing |

> [!IMPORTANT]
> **These are experiments to find out how far this radio can go, not a firmware to install and follow.** They are published so that other people can take the pieces they want
> into their own firmware or programs, with credit. I have no time to maintain or keep improving this as a product: expect no releases, no support and slow answers.
> [What to take, and how](#take-the-pieces).

> [!WARNING]
> **This is a proof of concept, tested on one radio.** It has transmitted on that radio, up to 50 W in CW and 25 W in SSB, but its harmonics have not been measured. An FPGA image that does not start cannot be repaired from
> the SD card: it needs the radio opened and a JTAG adapter. Read [Flashing and risks](docs/flashing.md) before thinking of trying it.
> The [viewer](#the-viewer-works-with-a-stock-radio) works with an unmodified radio and none of this applies to it.

## What it looks like

In this mode the radio sends Yaesu's scope data and the I/Q together, so both sides of every picture are **the same seconds of the same recording**, drawn by the same code.
The strip on top is the whole span the radio is watching, and the box is the piece shown below it.

### 200 kHz span: 253 Hz per point becomes 9.5

An AM station with somebody talking, one thirtieth of what the radio is receiving. Every curved line on the right is a harmonic of the voice.

![200 kHz span, 7 kHz of it: a voice](docs/img/span200_voice.webp)

### 100 kHz span: 126 Hz per point becomes 4.8

A voice on an AM station. Yaesu's data shows that there is something. The I/Q shows every harmonic of the voice, going up and down with it.

![100 kHz span, 4 kHz of it: a voice](docs/img/span100_voice.webp)

The station next to it, with music: held notes, one line each.

![100 kHz span, 5 kHz of it: music](docs/img/span100_music.webp)

### 50 kHz span: 63 Hz per point becomes 4.8

![50 kHz span, 3 kHz of it: a voice](docs/img/span50_voice.webp)

![50 kHz span, 4.5 kHz of it: music](docs/img/span50_music.webp)

Two CW stations 600 Hz apart, in the quiet end of 40 m:

![50 kHz span, 1.6 kHz of it: CW](docs/img/span50_cw.webp)

### Or faster instead of finer: 30 rows per second become 120

The PC chooses, because it has the samples. One second of a 100 kHz span:

![100 kHz span, 12 kHz of it, one second: 30 rows against 120](docs/img/speed_span100.webp)

### 500 kHz and 1 MHz: finer, but not by as much

There is no room in the cable for all the samples, so they come in bursts: 203 Hz per point instead of 632, and 610 instead of 1,264. Noise is smoother and the weak carriers between stations show.

![500 kHz span, 30 kHz of it](docs/img/span500.webp)

![1 MHz span, 70 kHz of it](docs/img/span1000.webp)

*From 200 kHz up these are from FPGA v13. While its I/Q is on, Yaesu's own data comes 15 times a second instead of 30, and that is what the left side shows.*

<details>
<summary><b>10 kHz span and below: hardly any difference</b></summary>
<br>

Yaesu's own data is already fine there: 13 Hz per point at 10 kHz, 2.5 at 2 kHz. A good viewer is most of the difference. An SSB QSO:

![10 kHz span, 3 kHz of it: SSB](docs/img/span10_ssb.webp)
</details>

You can also get that detail by setting the radio to a narrow span, but then those few kHz are all you see. With the I/Q you keep the whole 200 kHz and zoom
where you want. The radio's own screen does not change.

### In the viewer

| | |
|:---:|:---:|
| ![FT8](docs/img/viewer_ft8_5.webp)<br>**FT8 on 7.074 MHz**, 5 kHz, 1.6 Hz per point | ![SSB](docs/img/viewer_ssb10.webp)<br>**An SSB QSO on 7.142 MHz**, 10 kHz |
| ![Broadcast](docs/img/viewer_bc50.webp)<br>**Broadcast stations**, 50 kHz, 77 rows/s | ![1 MHz](docs/img/viewer_w1000.webp)<br>**1 MHz at once**, in bursts |

**Look → Color** changes the whole display. From top to bottom: *Blue*, *Thetis* and *AnanSmart*; there are also *Fire* and *Greys*. With any of them, **Color by strength** (key S) gives the spectrum the colours of the waterfall: the stronger the signal, the hotter; in the last one it is on. Same seconds of 40 m in the three.

![The same signals with three sets of colours](docs/img/viewer_colors.webp)

## What was achieved

| | Stock | This project | State |
|---|---|---|---|
| Data that reaches the PC | 791 points of an 8-bit picture | **raw I/Q samples**, plus Yaesu's trace | on the radio |
| Continuous I/Q | none | **200 kHz** (312,500 samples/s): 3 frames lost of 261,058 in ten minutes | on the radio |
| Sample size | none | 16 bits to 100 kHz, 8 bits with shared exponent above | on the radio |
| Wider spans | none | 500 kHz and 1 MHz in bursts of 4,000 samples or more | on the radio |
| Finest detail at a 50 kHz span | 63 Hz | 0.6 Hz (the PC chooses) | on the radio |
| Waterfall | 30 rows/s | up to 120 rows/s | on the radio |
| FPGA to display link | 0.58 Mbit/s | **6.1 Mbit/s**, 10 times | on the radio |
| Display to PC link, as read | 1.4 Mbit/s | **6.75 Mbit/s** | on the radio, stock firmware too |
| **Touch screen, keys and knobs from the PC** | none | menus, long presses, the dial | on the radio |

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
git clone https://github.com/JanitorHead/ft710-lab && cd ft710-lab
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

### Everything Yaesu's CAT leaves out

Menus, scope settings, long presses, soft keys: much of this radio can only be reached with a finger. Here the PC has that finger, in two ways.
Both need our display firmware, 01-93 or later.

**With the mouse.** The **Radio screen** button opens the panel: click to touch, wheel for the FUNC knob, and buttons for the front keys, so every menu is within reach of the mouse.
The picture comes over the same USB cable, or from a capture card on the radio's EXT-DISPLAY socket.

![The radio's screen in a window, with its keys and knobs below](docs/img/panel.webp)

*The window with a real picture of the radio's screen.*

![The FUNC menu, the span choice and the NB level, opened from the PC](docs/img/panel_radio.webp)

*Three things CAT cannot do, done from the PC on the radio.*

**With CAT commands.** `viewer.py --share-cat` opens a CAT port for other programs at `~/.cache/ft710-cat`. Yaesu's commands go to the radio as they are, so a logger can work next to the viewer, and there are new ones:

| Command | What it does |
|---|---|
| `XP066450;` | touch the screen at x 66, y 450 (800 x 480) |
| `XL066450;` | long touch |
| `XD400300;` ... `XU;` | finger down, or moved; finger up |
| `XKFUNC;` `XHNB;` | press a front key; hold it down |
| `XN2-03;` | turn the FUNC knob three steps back (1 dial, 2 FUNC, 3 STEP) |
| `XR;` | `XR1;` if the radio takes these orders |

If the PC goes silent with a finger or a key down, the radio lets go by itself.
Not accepted, whatever the PC sends: TUNE, MOX, PTT and power, which Yaesu's CAT already has, and the FUNC knob on the FIRMWARE UPDATE menu line.
**A touch is not stopped:** the screen can still start a voice or CW memory, and that transmits, and it can start a firmware update.

### The radio's screen without a capture card

With display 01-95, the **Radio screen** window shows what the radio shows, menus included, over the cable it already has.

> [!NOTE]
> **It is slow for now.** Good for menus, settings and a look from another room; not for tuning by eye or following the waterfall. For that, a capture card still wins, or the viewer's own spectrum.
> [What could make it faster](https://github.com/JanitorHead/ft710-lab/issues/5) is open.

![The FT-710 screen: meter, frequency, scope and waterfall](docs/img/screen_usb.webp)

*Not a photo and not a capture card: the dots of the radio's screen as they came over USB.*

| Measured on the radio | Alone | With the I/Q on |
|---|---|---|
| Until the picture is whole | 0.5 s | 2.9 s |
| Meter and frequency, time between changes | 0.23 s | 1.2 s |
| Scope, time between changes | 0.38 s | 2.0 s |

With a menu open there is less to send: the meter then changes every 0.08 s. The I/Q fills nearly all of the cable, and the screen takes what is left. The radio's own screen does not flicker while the PC looks, and draws about 15 % fewer scope lines.

A picture from a script: `screen.py PICTURE.png`.

### The SD card stays in the radio

Trying firmware means taking the card to the PC and back every time. With display 01-95 already in the radio, the PC writes the file on the card through the same cable:

```
python3 viewer/sdcard.py FT-710_DISPLAY_V0195.SFL
```

On the radio: 4.4 MB in 34 s. The radio reads the file back from the card and compares it. If the PC dies half way, the radio removes the piece by itself after 5 s (tried). It takes only `FT-710_*.SFL`, and **it installs nothing**:
that is still FIRMWARE UPDATE in the menu, where Yaesu's updater saw the file as `Ready`. The first time, 01-95 itself has to go in with the card.

## The radio in SDR programs

![SDR++ receiving 192 kHz of the 40 m band from the FT-710 and recording a station](docs/img/sdrpp.webp)

*SDR++, untouched, receiving from the FT-710 at night on 40 m.*

Tick **SDR programs** in the viewer (or start it with `--bridge`) and the radio appears on the network as a **Hermes-Lite 2**, which many programs already know. Listen to any signal in 192 kHz without moving the
dial, record the band, or decode several signals at once with up to four receivers.

| Program | What to choose | State |
|---|---|---|
| [SDR++](https://github.com/AlexandreRouma/SDRPlusPlus) | source *Hermes*, 192 kHz, Refresh | on the radio: 15 s of audio recorded without a gap |
| SDR Console | *Hermes-Lite 2* | not tried yet |
| Station Master Pro | rig *HPSDR P1*, with the address of the PC and port 1024 | on the radio: spectrum and waterfall, no stalls |
| Quisk, SparkSDR, piHPSDR and others for openHPSDR protocol 1 | *Hermes-Lite 2* | not tried yet |

![Station Master Pro with 40 m from the FT-710 and the stations of the cluster on top](docs/img/stationmaster.webp)

*Station Master Pro on the same radio. It asks for 384 kHz, so the edges are empty.*

- **Station Master Pro** ignores 127.0.0.1: on the same PC, give it the PC's address on the network (192.168.x.x). Remove the FT-710 from its list of rigs, and the serial ports of the radio from *3rd Party Apps CAT*: the viewer needs them. Open the viewer first.
- **Link dial** (on at first): tune in the program and the radio goes there. If the program has a [TCI](https://github.com/ExpertSDR3/TCI) server on the same computer, as Station Master Pro and Thetis do, it also works the other way round: turn the knob of the radio and the program follows, and the mode (LSB, USB, CW...) goes along in both directions. Without TCI the radio follows what the program gives as its transmit frequency, in SDR++ the middle of its window, and the mode stays as it is. Tried with Station Master Pro.
- Needs the modified FPGA and display. Pick 192 kHz at most: at 384 the edges are empty.
- **It only receives.** Whatever the program sends to transmit is thrown away.
- While a program is receiving, it decides the window of the radio's scope. If it asks for a frequency more than 500 kHz away, the dial goes there too, because the radio's input filters follow the dial.
- From another computer, open UDP port 1024 in the firewall of the PC next to the radio, only for your own network: anybody who reaches it can move the scope and the dial.
- One program at a time. The gain slider of the program works.

## Take the pieces

This is what the repository is for. Each piece stands on its own, and the MIT licence lets you use, change and sell it. **All it asks for is credit:** keep the copyright notice in what you copy,
and a line in your README with a link here is appreciated. Fork freely; there is no need to ask.

| You make | Start here |
|---|---|
| A PC program that already shows the FT-710 scope | [Stream format](docs/stream-format.md): how to turn it on and decode it. [`viewer/stream.py`](viewer/stream.py) is a reference decoder of about 100 lines |
| Custom display firmware | [Merging with other firmware](docs/how-it-works.md#merging-with-other-firmware): `build.py --image` adds the relay after your image, and stops if both want the same hook |
| Something that feeds I/Q to SDR programs | [`viewer/bridge.py`](viewer/bridge.py): a Hermes-Lite 2 in 150 lines, for any source of samples |
| The dial of a program with TCI | [`viewer/tci.py`](viewer/tci.py): a client in 50 lines, no libraries |
| A remote panel | [`display/remote.c`](display/remote.c), [`viewer/remote.py`](viewer/remote.py) and [`viewer/catport.py`](viewer/catport.py): touch, keys and knobs from the PC, with a stock FPGA. [Message format](docs/stream-format.md#orders-to-the-panel) |
| The screen on the PC | [`display/screen.c`](display/screen.c) and [`viewer/screen.py`](viewer/screen.py): only what changed, packed, in the CPU's idle time. [Format](docs/stream-format.md#the-screen) |
| Files into the radio | [`display/file.c`](display/file.c) and [`viewer/sdcard.py`](viewer/sdcard.py): the SD card written from the PC. [Format](docs/stream-format.md#a-file-to-the-sd-card) |
| Only a faster link between the FPGA and the display | [`fpga/fast.py`](fpga/fast.py): 8 times faster by changing five lookup tables |
| Something new in this FPGA, or in another Artix-7 | [`fpga/fabric.py`](fpga/fabric.py), [`fpga/graft.py`](fpga/graft.py) and [`fpga/audit.py`](fpga/audit.py): a router for free wires, a placer, and checks for what a netlist simulation cannot see |

## Status

Where the experiments stand. The open ones may or may not get done here; take any of them.

- [x] FPGA v13 and display 01-93 on the radio: 200 kHz continuous, recovery from lost bytes, the panel from the PC
- [x] Display 01-95 on the radio: [its screen over USB](#the-radios-screen-without-a-capture-card) and [update files to the SD card](#the-sd-card-stays-in-the-radio)
- [x] [The patches](patches/), with [the risks](docs/flashing.md)
- [x] [The radio in SDR programs](#the-radio-in-sdr-programs), tried with SDR++ and Station Master Pro
- [ ] [The same with SDR Console, Quisk and others](https://github.com/JanitorHead/ft710-lab/issues/3)
- [x] Transmitting with FPGA v13 on the radio: CW up to 50 W and SSB up to 25 W, on seven bands from 80 to 10 m
- [ ] [Harmonics and spurious signals when transmitting](https://github.com/JanitorHead/ft710-lab/issues/2): not measured, it takes a spectrum analyser
- [ ] [The viewer on Windows and macOS](https://github.com/JanitorHead/ft710-lab/issues/4)

**Ideas to take further.** Each one says what is known, what it would give and what is in the way:

- [A faster picture of the radio's screen over USB](https://github.com/JanitorHead/ft710-lab/issues/5): it works, at 2 to 4 changes a second
- [500 kHz and 1 MHz without gaps](https://github.com/JanitorHead/ft710-lab/issues/6): send the spectrum, not the samples. The cable itself is nearly full
- [A finer spectrum on the radio's own screen](https://github.com/JanitorHead/ft710-lab/issues/7): little to gain on 800 pixels
- [Sound in the viewer, and the last minutes again](https://github.com/JanitorHead/ft710-lab/issues/8): click a signal and hear it, or go back to what went by. Only PC code
- [Remove power supply noise with the I/Q](https://github.com/JanitorHead/ft710-lab/issues/9): about 3 dB in a prototype, with noise the radio's NB does not remove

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
- The colours *Thetis* and *AnanSmart* of the viewer imitate **[Thetis](https://github.com/ramdor/Thetis)** and the **[AnanSmart skin by OE3IDE](https://www.oe3ide.com/oe3ide-anansmart-thetis-skin/)**.

Made with the help of AI (Claude): much of the code, the analysis and these documents. What is marked "on the radio" was measured on a real FT-710.

## License and disclaimer

[MIT](LICENSE). An independent project, not affiliated with or endorsed by Yaesu. Yaesu and FT-710 are trademarks of their owner. You are responsible for your radio and for
transmitting within your licence.
