#!/bin/bash
set -euo pipefail
case "$1" in fedora45|arch) ;; *) exit 2;; esac
cd "$(dirname "$0")/.."
cd "build/guests/$1"
test -s verified && test -s verified.sha256
sha256sum -c verified.sha256
archive=$(awk '{print $2}' verified.sha256)
opts=(--delay-directory-restore --no-same-owner --no-same-permissions --no-xattrs --warning=no-unknown-keyword)
destination=root
if [ "${2:-}" = flat ];then test "$1" = fedora45;destination=flat;fi
if [ ! -d "$destination" ];then
    mkdir -p staging
    if [ "$1" = arch ];then
        tar "${opts[@]}" -C staging --strip-components=1 --exclude='root.x86_64/dev/*' -xf "$archive"
    else
        mkdir -p oci
        tar "${opts[@]}" -C oci -xf "$archive"
        digest=$(jq -r '.manifests[0].digest|split(":")[1]' oci/index.json)
        manifest="oci/blobs/sha256/$digest"
        echo "$digest  $manifest"|sha256sum -c -
        test "$(jq '.layers|length' "$manifest")" = 1
        digest=$(jq -r '.layers[0].digest|split(":")[1]' "$manifest")
        layer="oci/blobs/sha256/$digest"
        echo "$digest  $layer"|sha256sum -c -
        tar "${opts[@]}" -C staging --exclude='dev/*' --exclude='./dev/*' -xf "$layer"
    fi
    test -e staging/usr/bin/bash
    mv -T staging "$destination"
fi
cd "$destination"
grep '^NAME\|^VERSION' usr/lib/os-release|head -3
ls -l usr/bin/{bash,*dnf*,rpm,pacman} 2>/dev/null || true
