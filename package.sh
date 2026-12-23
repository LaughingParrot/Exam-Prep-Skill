#!/usr/bin/env sh
# Build dist/exam-prep-slides.zip: the skill's folder, with the licence and the third-party notices inside.
set -e
cd "$(dirname "$0")"
rm -rf dist/exam-prep-slides dist/exam-prep-slides.zip
mkdir -p dist
cp -r skills/exam-prep-slides dist/
cp LICENSE THIRD_PARTY_NOTICES.md dist/exam-prep-slides/
cd dist
zip -qr exam-prep-slides.zip exam-prep-slides -x '*/__pycache__/*' '*.pyc' '*/.*'
echo "dist/exam-prep-slides.zip"
