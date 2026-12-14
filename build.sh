#!/bin/bash
# Builds the receiver bridge (bin/whobee_rx) and the demo player (bin/whobee_sim) against fpvDROID.
#   FPVDROID_DIR=/path/to/fpvDROID ./build.sh        (default: ~/Projects/ext/fpvDROID)
# On SteamOS, run it inside a Debian/Ubuntu distrobox with cmake, ninja and g++ installed.
set -euo pipefail
cd "$(dirname "$0")"
FPV=${FPVDROID_DIR:-$HOME/Projects/ext/fpvDROID}
[ -d "$FPV/native" ] || git clone https://github.com/Auburn/fpvDROID.git "$FPV"
export FPVDROID_MIPS_PREFIX=${FPVDROID_MIPS_PREFIX:-mipsel-linux-gnu-}
cmake -S bridge -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DFPVDROID_DIR="$FPV"
ninja -C build whobee_rx whobee_sim kp_gen
mkdir -p bin && cp build/whobee_rx build/whobee_sim bin/
cp "$(find build -name kp_gen -type f | head -1)" bin/ 2>/dev/null || true
echo "Built. Make the demo recordings with ./make-demo.sh, then run ./launch.sh"
