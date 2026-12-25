#!/bin/bash
# Copy first. Never bind the previous project's desks filesystem read-write.
set -euo pipefail
cd "$(dirname "$0")/.."
src=$(realpath ../background/artifacts/optimization-v15/compat/debian13/rootfs)
base=$PWD/build/guests/debian13
cd "$base"
test -f "$src/usr/bin/gnome-shell"
if ! test -d desks; then
    mkdir parts
    cp -a --no-preserve=ownership --reflink=auto "$src/." parts/
    mv -T parts desks
fi
test "$base/desks" = "$(realpath desks)"
test -e files/firefox-esr_*_amd64.deb
test -f desks/usr/bin/gnome-shell
bwrap --unshare-all --die-with-parent --new-session --bind "$base/desks" / --dev /dev --proc /proc \
    --tmpfs /tmp --tmpfs /run --ro-bind "$base/files" /mnt \
    --chdir /mnt --clearenv --setenv LANG C.UTF-8 --setenv PATH /usr/sbin:/usr/bin:/bin \
    --setenv HOME /tmp --setenv DWN_DEBIAN_STAGING yes /bin/bash -euc '
    test "$DWN_DEBIAN_STAGING" = yes
    test -d /mnt/partial
    for p in *.deb; do dpkg-deb -x "$p" /; done
    ldconfig
    if test -d /usr/share/glib-2.0/schemas; then glib-compile-schemas /usr/share/glib-2.0/schemas; fi
    gnome-shell --version
    for app in plasmashell plasmoidviewer cinnamon cjs xfce4-panel xfconf-query Xvfb xauth xdotool; do command -v "$app"; done
    if command -v update-desktop-database; then update-desktop-database; fi
    if command -v gtk-update-icon-cache; then gtk-update-icon-cache -q -f -t /usr/share/icons/hicolor; fi
    update-mime-database /usr/share/mime
    fc-cache -f
    if command -v Xvfb; then command -v xauth; fi
    '
