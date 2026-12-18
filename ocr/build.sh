#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p build
/usr/bin/xcrun --sdk macosx clang -fobjc-arc -O2 -Wall -mmacosx-version-min=11.0 \
    -framework Foundation -framework CoreGraphics -framework Vision \
    vision.m -o build/vision-ocr
