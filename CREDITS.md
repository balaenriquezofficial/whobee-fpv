# Credits & thanks

Whobee FPV was made by **Whobeefpv**, built together with **Claude** (Anthropic's AI, through Claude Code). The hard part, receiving FPV video with a Wi-Fi adapter, is the work of these people and projects. Huge respect to all of them. 🙏

## The radio and decoders
- **[fpvDROID](https://github.com/Auburn/fpvDROID)** by **Auburn**: the radio, the analog decoder, HDZero support, the scan, the spectrum sweep and the simulated adapter used in demo mode. Whobee FPV is a desktop front end on top of it. GPL-2.0.
- **[kepyur](https://github.com/gilankpam/kepyur)** by **gilankpam**: the app fpvDROID is forked from, and the source of its HDZero decoder.
- **[wifi-sdr](https://github.com/snokvist/wifi-sdr)** by **snokvist** and **[devourer](https://github.com/OpenIPC/devourer)** by **OpenIPC**: they make the RTL8812BU adapter deliver raw radio samples. The idea that makes all of this possible.
- **[Play RX](https://github.com/scerstt/PlayRX)** by **scerstt**: smooth lines, antenna combining, off-channel tuning and sturdier USB streaming (through fpvDROID).
- **[FPVDesktopWiFiReceiver](https://github.com/Pwn3dP4nd4/FPVDesktopWiFiReceiver)** by **Pwn3dP4nd4**: the digital signal detector and the Wi-Fi marks (through fpvDROID).
- **[hdzero-goggle](https://github.com/hd-zero/hdzero-goggle)** by **HDZero**: the OSD font and layout (MIT, through fpvDROID).

## Tools
- **FFmpeg** for the DVR and the demo video, **Chrome / Brave** app windows, **CMake** and **Ninja**, **distrobox**.
- **Lenovo Legion Go S** and **SteamOS** by Valve, the hardware and OS it runs on.

## Music
The soundtrack of the short (`short/make_music.py`) is original, synthesized with numpy for this project.

If your work is used here and you're not credited properly, please open an issue and it'll be fixed right away.
