#!/bin/sh
# sh build.sh OUT_DIR: renders both cuts with sound. Needs node + playwright, python + numpy, ffmpeg.
set -e
cd "$(dirname "$0")"; out=$1; mkdir -p "$out"
node render.js wide cues "$out/cues.json"
python3 sound.py "$out/cues.json" "$out/mix.wav"
for cut in wide tall; do (
  node render.js $cut "$out/$cut-silent.mp4"
  ffmpeg -v error -y -i "$out/$cut-silent.mp4" -i "$out/mix.wav" -map 0:v -map 1:a -c:v copy -af volume=2.5dB,alimiter=limit=0.8:level=0 -c:a aac -b:a 256k -ar 48000 -movflags +faststart "$out/judgeyourmodel-$cut.mp4"
) & done
wait
