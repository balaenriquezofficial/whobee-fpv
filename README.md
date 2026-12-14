# 🐝 Whobee FPV

**Watch 5.8 GHz analog and HDZero FPV video on a Legion Go S (SteamOS)**, using nothing but a cheap USB Wi-Fi adapter. No goggles, no capture card, no VRX module.

Whobee FPV is a desktop app built on the radio and decoders of **[fpvDROID](https://github.com/Auburn/fpvDROID)** by Auburn, which does the same on Android phones. The adapter's Realtek RTL8812BU chip is put into a raw-sample mode, so it works as a software-defined radio, and the video is decoded on the handheld's CPU.

<p align="center"><img src="docs/demo.gif" width="300" alt="Whobee FPV short"></p>

> ⚠️ **Work in progress.** Everything below runs in **demo mode** today: the real decoder plays a synthetic test transmitter. It has **not yet been tested with a real adapter** (mine, a TP-Link Archer T4U v3, hasn't arrived). Reports from anyone who tries it are very welcome.

| Analog (NTSC) | HDZero 720p60 |
|---|---|
| ![analog](docs/screens/1-analog.jpg) | ![hdzero](docs/screens/2-hdzero.jpg) |
| **Menu: bands, channels, DVR, demo** | **Spectrum sweep** |
| ![menu](docs/screens/3-menu.jpg) | ![spectrum](docs/screens/4-spectrum.jpg) |

## What it does
- **Analog** 5.8 GHz video, NTSC and PAL, any band (R, F, A, B, E, L) and channel.
- **HDZero** digital video (720p60, 1080p30, 540p90) with the flight controller's OSD.
- **Scan** finds your quad's channel. **Spectrum** sweeps 5.3-6.0 GHz and names analog, HDZero, DJI and Wi-Fi signals.
- On-screen signal strength (SNR), frame rate and lock status.
- **DVR**: records to `~/Videos/Whobee FPV` with ffmpeg.
- 4:3 / 16:9, fullscreen, keyboard and gamepad controls.
- **Demo mode**: try everything before the adapter arrives.

## Supported adapters
You need a **USB 3** adapter with the **Realtek RTL8812BU** chip (same list as fpvDROID):

| Adapter | USB ID | Status |
|---|---|---|
| TP-Link Archer T4U v3 | 2357:0115 | supported by fpvDROID · not yet tested in Whobee FPV |
| Comfast / generic RTL8812BU (fpvDROID's dev adapter) | 0bda:b812 | supported by fpvDROID |
| TP-Link Archer T3U / T3U Plus | 2357:012d / 2357:0138 | accepted, untested |

## Devices
| Device | App |
|---|---|
| Lenovo Legion Go S (SteamOS 3.9, KDE) | **Whobee FPV** (this repo) |
| Anbernic RG477V and Android 10+ phones with USB 3 | **[fpvDROID](https://github.com/Auburn/fpvDROID)** |

## Install (SteamOS / Linux)
```bash
git clone https://github.com/balaenriquezofficial/whobee-fpv && cd whobee-fpv
./build.sh                 # in a Debian/Ubuntu distrobox on SteamOS: needs cmake, ninja, g++; fetches fpvDROID
./make-demo.sh             # makes the demo recordings (about 320 MB)
sudo ./setup-adapter.sh    # once: frees the adapter from SteamOS's Wi-Fi driver, lets your user open it
./install-desktop.sh       # adds Whobee FPV to the app menu
./launch.sh
```
`sudo ./setup-adapter.sh --undo` gives the adapter back to SteamOS as a normal Wi-Fi card.

## How it works
- `bridge/whobee_rx.cpp`: a small C++ bridge that keeps fpvDROID's radio open, takes commands (scan, watch, sweep, gain, record) on stdin and writes the newest decoded picture to stdout. `whobee_sim` is the same bridge on fpvDROID's simulated adapter, for demo mode.
- `whobee.py`: a Python standard-library server on `127.0.0.1:8766`. Sends the picture over a WebSocket (newest frame only, for low delay) and the status over server-sent events, and records the DVR.
- `index.html`: the app screen (WebGL video, OSD, menus, spectrum). `launch.sh` opens it as a Chrome/Brave app window.

## Credits
Whobee FPV only exists because of other people's work. See **[CREDITS.md](CREDITS.md)**.

Made by **Whobeefpv** & **Claude** · [YouTube: whobeeFPV](https://www.youtube.com/@whobeeFPV)

## License
**GPL-2.0**, like fpvDROID (wifi-sdr is GPL-2.0-only). See [LICENSE](LICENSE).

The YouTube Short was made from `short/short.html` (screen recordings of demo mode, recorded at 1080x1920) and `short/make_music.py`.
