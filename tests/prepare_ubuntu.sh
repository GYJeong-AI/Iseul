#!/bin/bash
# Extract only official apt-validated packages inside a network-isolated root.
set -eu
case "$1" in
  noble|stonking) base=/tmp/dwn-toolchain/$1 ;;
  oracular|questing)
    cd "$(dirname "$0")/.."
    base="$PWD/build/guests/$1"
    test -s "$base/root/etc/dwn-apt-extracted" ;;
  *) exit 2 ;;
esac
test "$(realpath "$base/root")" = "$base/root"
grep -q "VERSION_CODENAME=$1" "$base/root/etc/os-release"
grep -q 'Download complete' "$base/download.log"
exec bwrap --unshare-all --die-with-parent --new-session --bind "$base/root" / \
    --dev /dev --proc /proc --tmpfs /run --tmpfs /tmp --ro-bind "$base/files" /mnt \
    --chdir /mnt --clearenv --setenv LANG C.UTF-8 --setenv PATH /usr/sbin:/usr/bin:/bin \
    --setenv HOME /tmp --setenv DWN_BASE_STAGING yes /bin/bash -ec '
    test "$DWN_BASE_STAGING" = yes
    set -- *.deb
    if [ ! -f /etc/dwn-apt-extracted ] || [ "$(cat /etc/dwn-apt-extracted)" != "$#" ]; then
    i=0
    for p in *.deb; do
        dpkg-deb -x "$p" /
        i=$((i+1))
        if (( i % 100 == 0 )); then echo "unpacked $i"; fi
    done
    echo "$i packages"
    echo "$#" > /etc/dwn-apt-extracted
    fi
    ldconfig
    update-mime-database /usr/share/mime
    gio-querymodules /usr/lib/x86_64-linux-gnu/gio/modules
    glib-compile-schemas /usr/share/glib-2.0/schemas
    /usr/lib/x86_64-linux-gnu/gdk-pixbuf-2.0/gdk-pixbuf-query-loaders --update-cache
    if [ ! -s /etc/machine-id ]; then dbus-uuidgen > /etc/machine-id; fi
    gtk-update-icon-cache -f -t /usr/share/icons/Adwaita || :
    fc-cache -f
    gnome-shell --version
    python3 -c "import gi, cairo"
'
