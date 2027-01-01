<h1 align="center">ft710-lab</h1>

<p align="center"><b>Things a Yaesu FT-710 could not do, with nothing but the radio and its USB cable.</b><br>
Real I/Q from a modified FPGA, the radio's own screen on the PC without a capture card, a finger for the PC, and new firmware without touching the SD card.<br>
No RF tap, no second receiver, no soldering.</p>

<p align="center">
<a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-3fa9ff"></a>
<img alt="Status: proof of concept" src="https://img.shields.io/badge/status-proof%20of%20concept-ffb020">
<img alt="Radio: Yaesu FT-710" src="https://img.shields.io/badge/radio-Yaesu%20FT--710-8b9ab2">
<img alt="FPGA: Artix-7 XC7A50T" src="https://img.shields.io/badge/FPGA-Artix--7%20XC7A50T-8b9ab2">
<img alt="Built without Vivado" src="https://img.shields.io/badge/built%20without-Vivado-8b9ab2">
</p>

<p align="center">
<a href="#what-is-new-here">What is new here</a> ·
<a href="#what-we-found-inside-the-radio">What we found</a> ·
<a href="#the-viewer">Try the viewer</a> ·
<a href="#the-modified-firmware">Firmware and risks</a> ·
<a href="#take-the-pieces">Take the pieces</a> ·
<a href="#documentation">Documentation</a>
</p>

![Left: Yaesu's scope data, a blur. Right: the same signals from the I/Q stream, every harmonic of a voice apart](docs/img/hero.webp)

*Real recordings at 7.3 MHz, at night. **Left:** the scope data Yaesu sends to the PC. **Right:** the I/Q from the modified FPGA. Same radio, same cable, same seconds, same colours.*

> [!IMPORTANT]
> **These are experiments to find out how far this radio can go, not a firmware to install and follow.** They are published so that other people can take the pieces they want, with credit.
> I have no time to maintain this as a product: expect no releases, no support and slow answers.
>
> **Most of it needs modified firmware, tested on one radio, and that has [risks](#the-modified-firmware).** The [viewer](#the-viewer) works with an unmodified radio.

## What is new here

In January 2027 we went through every FT-710 project we could find. The [other firmwares](#other-firmware-for-this-radio) improve what the radio does on its own front panel; this one opens its USB cable.
**As far as we know, nobody had done any of this on an FT-710.** If somebody did, open an issue and it will say so here, with a link.

| | How it was done until now | Here |
|---|---|---|
| [**Real I/Q out of the radio**](#the-raw-iq) | an RF tap and a second receiver. Over USB, only a drawing of the spectrum: 791 points | the samples themselves, from inside the radio: 200 kHz of band without gaps, detail 26 times finer |
| [**A modified FPGA**](#how-it-works) | not done: there is no source code, and the chip is 82 % full | a new circuit grafted into Yaesu's finished image, with free tools, and running in a radio |
| [**The FT-710 as a network SDR**](#the-radio-in-sdr-programs) | programs get its audio and Yaesu's scope | SDR++ and others tune inside 192 kHz of it, with up to four receivers, as if it were a Hermes-Lite 2 |
| [**Its real screen on the PC**](#the-radios-screen-without-a-capture-card) | a video adapter and a capture card, or a program that draws something similar | the very dots of the screen, over the USB cable, 21 times a second |
| [**A finger for the PC**](#a-finger-for-the-pc) | your hand, or a mouse plugged into the radio. CAT does not reach many menus | touch, long touch and drag, 16 front keys and three knobs, by mouse or by script |
| [**New firmware through the cable**](#new-firmware-without-touching-the-sd-card) | take the SD card to the PC and back, every time | written to the card inside the radio, checked, and installed from the PC |

All of it has worked on a real radio. The numbers in this page were measured there.

## What we found inside the radio

Things we have not seen written anywhere else, useful to anybody who works on it:

- **Clean I/Q was there all along,** centred on the scope and filtered to its span, in a memory right before Yaesu's FFT. [Where](docs/how-it-works.md#where-the-iq-is)
- **The USB scope link has room to spare.** The PC sets its speed, also with stock firmware: 6.75 Mbit/s without an error, when 1.5 are enough for Yaesu's data. [Measured](docs/how-it-works.md#the-path-of-the-scope-data)
- **The link from the FPGA to the display goes 8 times faster** by changing the contents of five lookup tables. Not one wire moves. [How](docs/how-it-works.md#eight-times-faster-with-five-lookup-tables)
- **The scope bridge works in both directions.** Yaesu only listens to the PC in a factory test. That forgotten wire now carries touches, keys and files. [How](docs/how-it-works.md#the-panel-from-the-pc-displayremotec)
- **The radio has free time.** The kernel of the display has an empty hook for it, and the whole screen is packed there.
- **One lost byte can switch the radio off.** Yaesu's firmware never clears an overrun in the serial link between its two processors; after three messages without an answer the display restarts. Ours clears it. [The story](docs/log.md#v9-the-radio-switched-itself-off)
- **The memory of the display survives an update,** because the restart does not cut its power. New code that expects a clean start finds what the old one left. [The story](docs/log.md#display-01-94-rubbish-instead-of-the-screen)
- **The scope's true scale over USB:** point 425 is the centre and the span covers 791 points, not 800 nor 850. [More](docs/how-it-works.md#the-frequency-scale-of-yaesus-trace)
- **The radio ignores a scope start** (`FD002`) that is not in the same band segment as the dial. Segments change just above 2, 4 and 8 MHz, among others.

These rest on the work of [Reid-n0rc](https://github.com/Reid-n0rc/FT-710_Firmware), who recovered the FPGA netlist and documented the firmware. Without it there would be nothing here.

**Where to start**

- *You have an FT-710 and want a look:* [the viewer](#the-viewer). Nothing in the radio changes.
- *You write programs or firmware:* [take the pieces](#take-the-pieces). This is what the repository is for.
- *You are thinking of flashing your radio:* [the modified firmware](#the-modified-firmware), the risks first.
- *You want to know how it was done:* [how it works](#how-it-works), then the [engineering log](docs/log.md).

In the sections below, **display** is our firmware for the display CPU, version 01-9A, and **FPGA** is our image v13. Without the FPGA, the display alone should do its part with Yaesu's: that has been simulated, not tried on a radio.
The MAIN and DSP processors stay as Yaesu made them.

## The raw I/Q

Yaesu sends the PC a picture of the spectrum: 791 points, 8 bits, 30 times a second. With the samples, the PC makes its own, as fine or as fast as it wants.

| Span | One point of Yaesu's data | With the I/Q | The samples |
|---|---|---|---|
| 50 kHz | 63 Hz | 4.8 Hz, down to 0.6 | all, 16 bits |
| 100 kHz | 126 Hz | 4.8 Hz | all, 16 bits |
| 200 kHz | 253 Hz | 9.5 Hz | all, 8 bits with shared exponent |
| 500 kHz | 632 Hz | 203 Hz | in bursts: the cable has no room for more |
| 1 MHz | 1,264 Hz | 610 Hz | in bursts |

- **Or faster:** up to 120 rows of waterfall per second instead of 30.
- **Without gaps to 200 kHz:** in ten minutes, 3 frames lost of 261,058.
- **At 10 kHz and below there is hardly any difference:** Yaesu's data is already fine there. With the I/Q you get that detail anywhere in the 200 kHz, without narrowing the span.
- The radio's own screen does not change.

![200 kHz span, 7 kHz of it: a voice](docs/img/span200_voice.webp)

*A 200 kHz span, and 7 kHz of it: an AM station with somebody talking. Every curved line on the right is a harmonic of the voice. **[More pictures, span by span](docs/gallery.md)**: voices, music, CW, FT8, SSB, 1 MHz.*

To read it from your own program: [Stream format](docs/stream-format.md).

## The radio's screen without a capture card

*Needs our display.* The **Radio screen** button of the viewer opens it.

![The radio's screen in a window, with its keys and knobs below](docs/img/panel.webp)

*Not a photo, and not from a capture card: these are the dots of the radio's screen, as they came over USB.*

The cable has no room for it: a whole screen takes more than two seconds to cross. So it is done as old video games did on machines that could not redraw theirs: the waterfall is scrolled instead of sent, the needle moves without sending the figures next to it, and only
what changes travels. [How](docs/how-it-works.md#the-screen-over-usb-displayscreenc)

| Measured on the radio | First version, 01-95 | Now, 01-9A | Now, with the I/Q on |
|---|---|---|---|
| The whole screen, when it opens | 0.5 s (2.9 s with the I/Q) | 0.24 s | 0.67 s |
| Spectrum, pictures a second | 2.6 (0.5 with the I/Q) | 21 | 14 |
| Needle and frequency, a second | about 4 (0.8 with the I/Q) | 15 | 14 |

The radio draws 25 pictures a second, so that is the most there can be. With the I/Q on, the radio's own scope goes down to 15 a second, and the cable is full.
**It has a price:** while a PC is looking, the radio's own screen draws about 19 pictures a second instead of 25, or 16 with the I/Q. Nobody looking, it is as always.

- For one picture from a script, with the viewer closed: `venv/bin/python viewer/screen.py PICTURE.png`.
- A capture card on the EXT-DISPLAY socket also works in the same window.

## A finger for the PC

*Needs our display.* Menus, scope settings, long presses, soft keys: much of this radio can only be reached with a finger. Here the PC has that finger.

**With the mouse,** on the picture of the screen: click to touch, wheel for the FUNC knob, and buttons for the front keys. Every menu is within reach.

![The FUNC menu, the span choice and the NB level, opened from the PC](docs/img/panel_radio.webp)

*Three things Yaesu's CAT cannot do, done from the PC on the radio.*

**With commands.** `viewer.py --share-cat` opens a CAT port for other programs at `~/.cache/ft710-cat`. Yaesu's commands go to the radio as they are, so a logger can work next to the viewer, and there are new ones:

| Command | What it does |
|---|---|
| `XP066450;` | touch the screen at x 66, y 450 (800 x 480) |
| `XL066450;` | long touch |
| `XD400300;` ... `XU;` | finger down, or moved; finger up |
| `XKFUNC;` `XHNB;` | press a front key; hold it down |
| `XN2-03;` | turn the FUNC knob three steps back (1 dial, 2 FUNC, 3 STEP) |
| `XR;` | `XR1;` if the radio takes these orders |

**What the PC can and cannot press**

- **Refused by the radio:** TUNE, MOX, PTT and power, which Yaesu's CAT already has, and the FUNC knob on the FIRMWARE UPDATE line.
- **A touch is not stopped:** the screen can start a voice or CW memory, and that **transmits**. It can also start a firmware update, and that is left open on purpose, for the next section.
- If the PC goes silent with a finger or a key down, the radio lets go by itself.

## New firmware without touching the SD card

*Needs our display; the first time it goes in with the card.* Whoever tries firmware takes the card to the PC and back dozens of times. Here the card stays in the radio:

1. **Send the file,** with the viewer closed: `venv/bin/python viewer/sdcard.py FT-710_DISPLAY_V019A.SFL`. 3.3 MB take less than half a minute. The radio reads it back from the card and compares it.
2. **Keep the meter still,** or the update can fail: RF gain to zero (CAT `RG0000;`).
3. **Install it from the PC,** on the picture of the screen: FUNC, EXTENSION SETTING, SD CARD, FIRMWARE UPDATE, UPDATE and OK. Yaesu's own updater does the work and checks the file again.
   **One page does not reach the PC:** the list of files with its ticks. Look at it on the radio, or through a capture card. The ones before and after it do.
4. The radio switches itself off when it ends. CAT switches it on.

- **The last five versions of our display went in this way,** without touching the radio. With a script that presses and looks, the last one took 37 seconds from the first touch to the radio receiving again.
- **Sending installs nothing.** Only names `FT-710_*.SFL` are taken. If the PC dies half way, the radio removes the piece by itself after 5 s. Tried.
- The [risks](#the-modified-firmware) of an update are the same as with the card.

## The radio in SDR programs

*Needs our display and FPGA.* Tick **SDR programs** in the viewer (or start it with `--bridge`) and the radio appears on the network as a **Hermes-Lite 2**, which many programs already know. Listen to any signal
in 192 kHz without moving the dial, record the band, or decode several signals at once with up to four receivers.

![SDR++ receiving 192 kHz of the 40 m band from the FT-710 and recording a station](docs/img/sdrpp.webp)

*SDR++, untouched, receiving from the FT-710 at night on 40 m.*

| Program | What to choose | State |
|---|---|---|
| [SDR++](https://github.com/AlexandreRouma/SDRPlusPlus) | source *Hermes*, 192 kHz, Refresh | on the radio: 15 s of audio recorded without a gap |
| Station Master Pro | rig *HPSDR P1*, with the address of the PC and port 1024 | on the radio: spectrum and waterfall, no stalls |

- **It only receives.** Whatever the program sends to transmit is thrown away.
- **192 kHz at most.** At 384 the edges are empty.
- **Link dial** (on at first): tune in the program and the radio goes there. With a program that has a [TCI](https://github.com/ExpertSDR3/TCI) server, the knob of the radio moves the program too, and the mode goes along both ways.
- One program at a time. Its gain slider works.
- Others that know the Hermes-Lite 2 (openHPSDR protocol 1) may work. Only these two were tried.

<details>
<summary><b>Details: the dial, other computers, Station Master Pro</b></summary>
<br>

- While a program is receiving, it decides the window of the radio's scope. If it asks for a frequency more than 500 kHz away, the dial goes there too, because the radio's input filters follow the dial.
- **TCI** must be on the same computer, as with Station Master Pro and Thetis; tried with Station Master Pro. Without TCI the radio follows what the program gives as its transmit frequency, in SDR++ the middle of its window, and the mode stays as it is.
- **From another computer,** open UDP port 1024 in the firewall of the PC next to the radio, only for your own network: anybody who reaches it can move the scope and the dial.
- **Station Master Pro** ignores 127.0.0.1: on the same PC, give it the PC's address on the network (192.168.x.x). Remove the FT-710 from its list of rigs, and the serial ports of the radio from *3rd Party Apps CAT*: the viewer needs them. Open the viewer first.

![Station Master Pro with 40 m from the FT-710 and the stations of the cluster on top](docs/img/stationmaster.webp)

*Station Master Pro on the same radio. It asks for 384 kHz, so the edges are empty.*
</details>

## The viewer

**A proof that the data is there, not a program to adopt:** it exists to show what comes out of the radio and to test it. Take its parts for yours.

One Python file and a few modules: spectrum, waterfall, click to tune, wheel through the radio's spans, free zoom, and an automatic mode in which the radio's scope follows what you look at.
**With an unmodified radio** it shows Yaesu's scope data. With the modified firmware, tick **High resolution** for the I/Q.

![The viewer with broadcast stations on 50 kHz](docs/img/viewer_bc50.webp)

```sh
git clone https://github.com/JanitorHead/ft710-lab && cd ft710-lab
python3 -m venv venv && venv/bin/pip install PySide6 numpy ft4222
venv/bin/python viewer/viewer.py --sim --iq      # no radio needed: a synthetic band
venv/bin/python viewer/viewer.py                 # the radio
```

- **On the radio,** set **SCU-LAN10** to ON in the menu, or the USB bridge does not appear.
- **Linux only.** Your user needs permission for the serial port (group `dialout` or `uucp`) and for the USB bridge:
  ```sh
  echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="0403", ATTR{idProduct}=="601c", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/70-ft710-scope.rules
  sudo udevadm control --reload && sudo udevadm trigger
  ```
- **Only one program at a time** can read the radio through that bridge.
- All options: `viewer.py --help`. To add it to the applications menu: `PYTHON=$PWD/venv/bin/python viewer/install.sh`. Options written after it stay in the menu entry, also when you install again.

## The modified firmware

> [!WARNING]
> **Tested on one radio.** An FPGA image that does not start cannot be repaired from the SD card: it needs the radio opened and a JTAG adapter, and nobody here has tried that. Read **[Flashing and risks](docs/flashing.md)** before thinking of it.

- [`patches/`](patches/) holds only what changes, not Yaesu's firmware. `patch.py` makes the update files from Yaesu's own download, and stops if it is not the exact version: DISPLAY V01-08 and SDR V01-04, for a radio with MAIN V01-12.
- **At power-up the radio is stock.** The I/Q is turned on by CAT and off by power-off.
- **Nothing in the transmit path was changed.** It has transmitted, up to 50 W in CW and 25 W in SSB, on seven bands from 80 to 10 m.

## How it works

```mermaid
flowchart LR
  ADC[ADC] --> DDC
  subgraph FPGA ["FPGA: Artix-7"]
    DDC["Yaesu's receiver<br/>and scope filter"] --> FFT["Yaesu's FFT"]
    DDC --> S["<b>stream.v</b><br/>I/Q packer"]
    FFT --> L["scope link<br/><b>up to 10 times faster</b>"]
    S --> L
  end
  subgraph CPU ["Display CPU, next to Yaesu's firmware"]
    R["<b>relay.c</b><br/>I/Q, without copying"]
    P["<b>screen.c</b><br/>the picture"]
    K["<b>remote.c</b><br/>touch, keys, knobs"]
    F["<b>file.c</b><br/>update files"]
  end
  L --> R
  R --> U
  P --> U
  U["FT4222<br/>USB bridge"] --> K
  U --> F
  F --> SD[SD card]
  U <--> V["<b>viewer</b><br/>or your program"]
```

1. **The samples were already there.** Right before Yaesu's scope FFT the FPGA holds clean I/Q, centred on the scope and filtered to its span.
2. **A new circuit was grafted into the finished bitstream.** About 330 LUTs and 230 flip-flops, placed and routed in free cells and wires by our own tools on top of
   [Project X-Ray](https://github.com/f4pga/prjxray). No Vivado, no source code from Yaesu, and not one of its flip-flops removed.
3. **The link to the display runs at up to 6.1 Mbit/s instead of 0.58** during the I/Q. New contents for five lookup tables make it 8 times faster, and the new circuit does the rest.
4. **10 KB of C in the display firmware** do the rest: pass the I/Q on without copying it, send the screen in the CPU's idle time, and take touches and files from the PC.
   The USB cable ends up carrying 6.75 Mbit/s, which is nearly all it can.

The long version: [How it works](docs/how-it-works.md). What failed on the way, and why: [Engineering log](docs/log.md).

## Take the pieces

Each piece stands on its own, and the MIT licence lets you use, change and sell it. **All it asks for is credit:** keep the copyright notice in what you copy,
and a line in your README with a link here is appreciated. Fork freely; there is no need to ask.

| You make | Start here |
|---|---|
| A PC program that shows the FT-710 scope | [`viewer/stream.py`](viewer/stream.py): a reference decoder of about 100 lines. [Format](docs/stream-format.md) |
| Something that feeds I/Q to SDR programs | [`viewer/bridge.py`](viewer/bridge.py): a Hermes-Lite 2 in 150 lines, for any source of samples |
| Something that follows the dial of a program with TCI | [`viewer/tci.py`](viewer/tci.py): a client in 50 lines, no libraries |
| A remote panel | [`display/remote.c`](display/remote.c), [`viewer/remote.py`](viewer/remote.py) and [`viewer/catport.py`](viewer/catport.py): touch, keys and knobs. [Format](docs/stream-format.md#orders-to-the-panel) |
| The radio's screen on the PC | [`display/screen.c`](display/screen.c) and [`viewer/screen.py`](viewer/screen.py): scrolled blocks, tiles and only what changed. [Format](docs/stream-format.md#the-screen) |
| A way to put files in the radio | [`display/file.c`](display/file.c) and [`viewer/sdcard.py`](viewer/sdcard.py). [Format](docs/stream-format.md#a-file-to-the-sd-card) |
| Custom display firmware | [Merging with other firmware](docs/how-it-works.md#merging-with-other-firmware): `build.py --image` adds ours after your image, and stops if both want the same hook |
| A faster link between the FPGA and the display | [`fpga/fast.py`](fpga/fast.py): 8 times, by changing five lookup tables |
| Something new in this FPGA, or in another Artix-7 | [`fpga/fabric.py`](fpga/fabric.py), [`fpga/graft.py`](fpga/graft.py) and [`fpga/audit.py`](fpga/audit.py): a router for free wires, a placer, and checks for what a netlist simulation cannot see |

## What is open

It may or may not get done here. Take any of them; each one says what is known and what is in the way.

[500 kHz and 1 MHz without gaps](https://github.com/JanitorHead/ft710-lab/issues/6) · [a finer spectrum on the radio's own screen](https://github.com/JanitorHead/ft710-lab/issues/7) ·
[sound in the viewer, and the last minutes again](https://github.com/JanitorHead/ft710-lab/issues/8) · [less power supply noise with the I/Q](https://github.com/JanitorHead/ft710-lab/issues/9)

Reports from other radios are welcome: [Contributing](CONTRIBUTING.md).

## Other firmware for this radio

They do other things, and very well. They change what the radio shows and offers on its own front panel, and go in with the SD card:

| | What it adds |
|---|---|
| [SQ9PD's mod](https://sq9pd.pl/ft-710) | SWR scan, CW decoder, manual tuner, a waterfall that moves as you tune |
| [KD9WI Edition](https://github.com/RiskAndReward1337/ft710-patcher) | on top of SQ9PD's: a four-row meter and a voice keyer |
| [M7XTD's custom firmware](https://ft710customfirmware.pages.dev/) | a redesigned screen, bar meters, SWR scan, CW decoder, keys to program. [Its research](https://github.com/nathan86daniels-commits/ft710-firmware-research) |
| [FT-710 simulator](https://github.com/RiskAndReward1337/ft-710-simulator) | not a firmware: the radio's own, running on a PC with a front panel in the browser |

Ours and theirs want the same free space in the display, so today it is one or the other. [Merging](docs/how-it-works.md#merging-with-other-firmware) is prepared and has never been tried on a radio.

## Documentation

| | |
|---|---|
| [Gallery](docs/gallery.md) | Yaesu's data against the I/Q, span by span, and the viewer |
| [How it works](docs/how-it-works.md) | the signal path, the FPGA from the inside, the graft, the display firmware, limits |
| [Stream format](docs/stream-format.md) | everything that goes through the cable: I/Q, status, orders to the panel, the screen, files |
| [Flashing and risks](docs/flashing.md) | what can go wrong, what can be recovered and how |
| [Build and simulate](docs/build.md) | from Yaesu's download to an update file, and every test |
| [Engineering log](docs/log.md) | what failed on the radio and why, version by version |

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
