#!/bin/bash
# 生成 ad-hoc 签名的 Capture.app。产物：build/Capture.app/Contents/MacOS/Capture
set -euo pipefail
cd "$(dirname "$0")"
SDK="$(xcrun --show-sdk-path)"
APP="build/Capture.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
clang -isysroot "$SDK" -arch arm64 -mmacosx-version-min=11.0 \
  -fno-objc-arc -fblocks -O2 -Wall -Wextra \
  -framework Foundation -framework AppKit -framework AVFoundation \
  -framework CoreAudio -framework AudioToolbox \
  -o "$APP/Contents/MacOS/Capture" main.m
cp Info.plist "$APP/Contents/Info.plist"
codesign --force --sign - --identifier local.werewolf.capture "$APP"
echo "$APP"
