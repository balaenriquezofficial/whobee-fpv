#!/bin/bash
# Adds Whobee FPV to the app menu.
cd "$(dirname "$0")" && sed "s|%DIR%|$PWD|g" whobee-fpv.desktop.in > ~/.local/share/applications/whobee-fpv.desktop && echo "Added to the app menu."
