#!/usr/bin/env sh
# Build dist/exam-prep-slides.zip for upload in Claude (Customize -> Skills).
set -e
cd "$(dirname "$0")/skills"
mkdir -p ../dist && rm -f ../dist/exam-prep-slides.zip
zip -r ../dist/exam-prep-slides.zip exam-prep-slides -x '*/__pycache__/*' '*.pyc'
echo "dist/exam-prep-slides.zip"
