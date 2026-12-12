#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail

# PCSX2's bundled 4.4 headers expect avcodec/avformat 58, avutil 56,
# swscale 5, swresample 3. Keep the ABI on the maintained 4.4 line.
version=4.4.9
archive="ffmpeg-$version.tar.xz"
sha256=c85dc1f9f35c34bcd1bbba3fdbb44ece296e13769f822534b28b7b1c7be302a1
output="$(realpath -m "${1:?output directory required}")"
target="${2:-win64}"
build="$(mktemp -d)"
trap 'rm -rf "$build"' EXIT
cd "$build"
curl --fail --silent --show-error --location --retry 3 --output "$archive" "https://ffmpeg.org/releases/$archive"
printf '%s  %s\n' "$sha256" "$archive" | sha256sum -c -
tar -xJf "$archive"
cd "ffmpeg-$version"

cross=()
case "$target" in
  win64)
    cross=(--target-os=mingw32 --arch=x86_64 --cross-prefix=x86_64-w64-mingw32- --enable-cross-compile --extra-ldflags=-static-libgcc)
    ;;
  native) ;; # Use the same codec set for Linux capture verification.
  *) echo 'Expected win64 or native' >&2; exit 2 ;;
esac
./configure --prefix="$build/install" "${cross[@]}" \
  --enable-shared --disable-static --disable-autodetect --disable-network \
  --disable-debug --disable-doc --disable-avdevice --disable-postproc \
  --disable-ffplay --disable-everything \
  --enable-muxer=mp4,matroska,avi,wav \
  --enable-demuxer=rawvideo,pcm_s16le,mov,matroska,avi,wav \
  --enable-encoder=mpeg4,ffv1,mjpeg,rawvideo,aac,ac3,pcm_s16le,flac \
  --enable-decoder=rawvideo,pcm_s16le,mpeg4,aac \
  --enable-filter=aresample,scale --enable-protocol=file

make -j "${JOBS:-4}"
make install

mkdir -p "$output/source" "$output/runtime" "$output/smoke-tools"
cp "$build/$archive" COPYING.LGPLv2.1 "$output/source/"
if [[ "$target" == win64 ]]; then
  for dll in avcodec-58 avformat-58 avutil-56 swscale-5 swresample-3; do
    install -m644 "$build/install/bin/$dll.dll" "$output/runtime/"
  done
  # Only the smoke tools need libavfilter; do not ship them with PCSX2.
  cp "$build/install/bin"/{ffmpeg.exe,ffprobe.exe,avfilter-7.dll} "$output/smoke-tools/"
else
  cp -a "$build/install/lib"/lib*.so* "$output/runtime/"
  cp "$build/install/bin"/{ffmpeg,ffprobe} "$output/smoke-tools/"
fi
