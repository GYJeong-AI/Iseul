#!/bin/bash
# Official Ubuntu base only, no host package installation.
set -euo pipefail
case "$1" in
    noble) version=24.04.5 ;;
    stonking) version=26.10 ;;
    *) exit 2 ;;
esac
dir=/tmp/dwn-toolchain/$1
url=https://cdimage.ubuntu.com/ubuntu-base/releases/$1/release
mkdir -p "$dir"
cd "$dir"
test "$(pwd -P)" = "$dir"
for file in SHA256SUMS SHA256SUMS.gpg; do
    curl --fail -LsS --retry 2 --max-time 45 "$url/$file" -o "$file"
done
gpgv --keyring /usr/share/keyrings/ubuntu-archive-keyring.gpg SHA256SUMS.gpg SHA256SUMS
file="ubuntu-base-$version-base-amd64.tar.gz"
if ! grep -F "$file" SHA256SUMS | sha256sum --check --status -; then
    curl --fail -LsS --retry 2 --max-time 160 "$url/$file" -o "$file"
fi
grep -F "$file" SHA256SUMS | sha256sum --check -
if [ ! -e root ]; then
    mkdir root
    tar --no-same-owner --no-same-permissions -xf "$file" -C root
fi
grep '^VERSION_' root/etc/os-release
