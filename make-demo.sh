#!/bin/bash
# Makes demo mode's synthetic recordings with fpvDROID's signal generator (about 160 MB each):
# an analog NTSC picture and an HDZero 720p60 picture, both on 5769 MHz (R4).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p demo && cd demo
../bin/kp_gen r4 --mhz 5769 --centre 5770 --seconds 1
../bin/kp_gen hdz --hdz --mhz 5769 --seconds 1
ls -la
