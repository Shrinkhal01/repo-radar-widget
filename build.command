#!/bin/bash
# Repo Radar: one-step build + install.
# Run:  bash build.command      (or double-click it in Finder)
# Everything it prints is also saved to build.log

cd "$(dirname "$0")" || exit 1
exec > >(tee build.log) 2>&1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
echo "== Repo Radar build  $(date) =="

# 1. Xcode must be installed and selected
if [ ! -d /Applications/Xcode.app ]; then
  echo "STOP: Xcode is not installed. Get it from the App Store, open it once, then run this again."
  exit 1
fi
if [ "$(xcode-select -p)" != "/Applications/Xcode.app/Contents/Developer" ]; then
  echo "Switching command-line tools to Xcode (asks for your Mac password once)..."
  sudo xcode-select -s /Applications/Xcode.app/Contents/Developer || exit 1
fi
if ! xcodebuild -checkFirstLaunchStatus >/dev/null 2>&1; then
  echo "STOP: open Xcode once, accept its license and let it finish installing components. Then run this again."
  exit 1
fi

# 2. Team ID from your Apple Development certificate (the OU= part)
TEAM=$(security find-certificate -c "Apple Development" -p 2>/dev/null \
       | openssl x509 -noout -subject 2>/dev/null \
       | sed -n 's/.*OU *= *\([A-Z0-9]\{10\}\).*/\1/p' | head -1)
if [ -z "$TEAM" ]; then
  echo "STOP: no Apple Development certificate."
  echo "In Xcode: Settings > Accounts > + (your Apple ID) > Manage Certificates > + > Apple Development"
  exit 1
fi
echo "Team ID: $TEAM"
sed -i '' "s/DEVELOPMENT_TEAM: \"[^\"]*\"/DEVELOPMENT_TEAM: \"$TEAM\"/" project.yml

# 3. Make the Xcode project
if ! command -v xcodegen >/dev/null; then
  echo "STOP: xcodegen missing. Run: brew install xcodegen"
  exit 1
fi
xcodegen generate || exit 1

# 4. Build (Release)
xcodebuild -project RepoRadar.xcodeproj -scheme RepoRadar -configuration Release \
           -derivedDataPath build -allowProvisioningUpdates build \
  | grep -E "error:|warning: .*\.swift|BUILD SUCCEEDED|BUILD FAILED|Signing|signing"
if [ ! -d build/Build/Products/Release/RepoRadar.app ]; then
  echo "BUILD FAILED (see the error: lines above)"
  exit 1
fi

# 5. Install into /Applications and start it
pkill -x RepoRadar 2>/dev/null
sleep 1
rm -rf /Applications/RepoRadar.app
cp -R build/Build/Products/Release/RepoRadar.app /Applications/
open /Applications/RepoRadar.app
echo "DONE: Repo Radar is running (radar icon in the menu bar)."
echo "Add the widget: right-click desktop > Edit Widgets > search 'Repo Radar'."
