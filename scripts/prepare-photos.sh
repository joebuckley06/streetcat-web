#!/bin/bash
# Prepare photos for the site: strip ALL metadata (incl. GPS), resize, convert to WebP.
# Usage: scripts/prepare-photos.sh <src_dir> <out_dir> name=file [name=file ...]
# Writes <out_dir>/<name>-1600.webp and <out_dir>/<name>-800.webp
set -euo pipefail

if [ $# -lt 3 ]; then
  echo "usage: $0 <src_dir> <out_dir> name=file [name=file ...]" >&2
  exit 2
fi

src_dir=$1
out_dir=$2
shift 2
mkdir -p "$out_dir"
tmp_dir=$(mktemp -d)
trap 'rm -rf -- "${tmp_dir:?}"' EXIT

for pair in "$@"; do
  name=${pair%%=*}
  file=${pair#*=}
  # Bake the camera's rotation into the pixels: stripping metadata also drops the orientation flag.
  full_jpg="$tmp_dir/$name-full.jpg"
  sips -s format jpeg "$src_dir/$file" --out "$full_jpg" >/dev/null
  read -r rotate flip < <(python3 -I "$(dirname "$0")/exif-orientation.py" "$full_jpg")
  if [ "$rotate" != "0" ]; then sips -r "$rotate" "$full_jpg" >/dev/null; fi
  if [ "$flip" = "horizontal" ]; then sips -f horizontal "$full_jpg" >/dev/null; fi
  for size in 1600 800; do
    tmp_jpg="$tmp_dir/$name-$size.jpg"
    sips -Z "$size" "$full_jpg" --out "$tmp_jpg" >/dev/null
    cwebp -quiet -q 78 -metadata none "$tmp_jpg" -o "$out_dir/$name-$size.webp"
  done
  echo "ok  $name  <-  $file"
done
