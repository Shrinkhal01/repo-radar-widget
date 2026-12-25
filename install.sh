#!/bin/bash
# Repo Radar: link the widget into Übersicht, then do a first scan.
cd "$(dirname "$0")" || exit 1

WIDGETS="$HOME/Library/Application Support/Übersicht/widgets"
mkdir -p "$WIDGETS"
ln -sfn "$PWD/ubersicht/repo-radar.widget" "$WIDGETS/repo-radar.widget"
echo "Linked widget into: $WIDGETS"

mkdir -p "$HOME/.repo-radar"
/usr/bin/python3 backend/radar.py --out "$HOME/.repo-radar/radar.json" --print
echo
echo "If the card does not show: Übersicht menu bar icon > Refresh All Widgets"
