#!/usr/bin/env bash
# User-only staging. There is no dpkg --install or host apt update here.
set -euo pipefail
suite=$1
extra=()
host=archive.ubuntu.com
case "$suite" in
  noble|stonking)
    cd "/tmp/dwn-toolchain/$suite"
    test -f root/var/lib/dpkg/status
    grep -q "VERSION_CODENAME=$suite" root/etc/os-release
    keyring="$PWD/root/usr/share/keyrings/ubuntu-archive-keyring.gpg"
    ;;
  oracular|questing)
    cd "$(dirname "$0")/.."
    mkdir -p "build/guests/$suite"
    cd "build/guests/$suite"
    mkdir -p root/var/lib/{dpkg,apt}
    touch root/var/lib/dpkg/status
    test ! -s root/var/lib/dpkg/status
    # No bootstrap archive is needed, so this also works for archived suites.
    extra=(base-files base-passwd bash dash libc-bin coreutils sed findutils grep
      util-linux dpkg tar gzip xz-utils hostname procps passwd gpgv media-types
      dbus-bin xkb-data gtk-update-icon-cache fonts-dejavu-core gsettings-desktop-schemas)
    if [ "$suite" = oracular ];then host=old-releases.ubuntu.com;fi
    keyring=/usr/share/keyrings/ubuntu-archive-keyring.gpg
    ;;
  *) exit 2 ;;
esac
shift
mkdir -p files/partial lists/partial empty
for pocket in "$suite" "$suite-updates"; do
    printf 'deb [arch=amd64 signed-by=%s] https://%s/ubuntu %s main universe\n' "$keyring" "$host" "$pocket"
done > ubuntu.list
cat > isolated.conf <<CONFIG
Dir::Etc::main "-";
Dir::Etc::parts "$PWD/empty";
Dir::Etc::sourcelist "$PWD/ubuntu.list";
Dir::Etc::sourceparts "$PWD/empty";
Dir::Etc::trusted "-";
Dir::Etc::trustedparts "$PWD/empty";
Dir::State "$PWD/root/var/lib/apt";
Dir::State::status "$PWD/root/var/lib/dpkg/status";
Dir::State::lists "$PWD/lists";
Dir::Cache "$PWD";
Dir::Cache::archives "$PWD/files";
Dir::Cache::pkgcache "";
Dir::Cache::srcpkgcache "";
Dir::Log "$PWD";
Acquire::Languages "none";
Acquire::Retries "2";
Acquire::https::Timeout "30";
APT::Architecture "amd64";
APT::Install-Recommends "false";
CONFIG
export APT_CONFIG="$PWD/isolated.conf"
packages=(gnome-shell gjs python3 python3-gi python3-gi-cairo python3-cairo dbus dbus-x11 dconf-service
 gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-soup-3.0 gir1.2-gdkpixbuf-2.0 librsvg2-common libglib2.0-bin
 gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-libav
 gstreamer1.0-tools libgl1-mesa-dri at-spi2-core fonts-noto-cjk gnome-shell-extension-ubuntu-dock
 gvfs gnome-terminal gir1.2-gtk-3.0 gir1.2-vte-2.91 glib-networking gstreamer1.0-plugins-bad)
if [ "$suite" != noble ]; then packages+=(ptyxis); fi
packages+=("${extra[@]}")
case "$1" in
    index) apt-get update > update.log 2>&1 || { tail -10 update.log; exit 1; }
           apt-get -y --print-uris --download-only install "${packages[@]}" > uris.log 2>&1 || { tail -12 uris.log; exit 1; }
           grep -E 'archive|disk space|newly installed' uris.log | head -3 || true
           apt-cache policy gnome-shell libadwaita-1-0 | head -17 ;;
    fetch) apt-get -y --download-only install "${packages[@]}" > download.log 2>&1 || { tail -14 download.log; exit 1; }
           tail -4 download.log ;;
    *) exit 2 ;;
esac
