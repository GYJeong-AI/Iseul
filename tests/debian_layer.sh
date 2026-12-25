#!/bin/bash
# Copy first. Never bind the previous project's root filesystem read-write.
set -euo pipefail
cd "$(dirname "$0")/.."
src=$(realpath ../background/artifacts/optimization-v15/compat/debian13/rootfs)
base=$PWD/build/guests/debian13
cd "$base"
test -f "$src/usr/bin/gnome-shell"
if ! test -d root; then
    mkdir stage
    cp -a --no-preserve=ownership --reflink=auto "$src/." stage/
    mv -T stage root
fi
test "$base/root" = "$(realpath root)"
test -e files/firefox-esr_*_amd64.deb
test -f root/usr/bin/gnome-shell
bwrap --unshare-all --die-with-parent --new-session --bind "$base/root" / --dev /dev --proc /proc \
    --tmpfs /tmp --tmpfs /run --ro-bind "$base/files" /mnt \
    --chdir /mnt --clearenv --setenv LANG C.UTF-8 --setenv PATH /usr/sbin:/usr/bin:/bin \
    --setenv HOME /tmp --setenv DWN_DEBIAN_STAGING yes /bin/bash -euc '
    test "$DWN_DEBIAN_STAGING" = yes
    test -d /mnt/partial
    for p in *.deb; do dpkg-deb -x "$p" /; done
    ldconfig
    if test -d /usr/share/glib-2.0/schemas; then glib-compile-schemas /usr/share/glib-2.0/schemas; fi
    gnome-shell --version
    firefox-esr --version
    if command -v Xvfb; then command -v xauth; fi
    '
