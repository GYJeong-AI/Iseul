#!/bin/bash
# Acquire official bootstrap archives. Verify primary signer and SHA-256 before use.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p "build/guests"
case "$1" in
 fedora45) key=4F50A6114CD5C6976A7F1179655A4B02F577861E
    base=https://dl.fedoraproject.org/pub/fedora/linux/releases/45/Container/x86_64/images
    archive=Fedora-Container-Base-Generic-45-1.4.x86_64.oci.tar.xz
    sum=cfd51bdc8a26bc6f23c6993145e19e9a2be4c7af2aefa1f309c5e05e5beac197 ;;
 arch) key=3E80CA1A8B89F69CBA57D98A76A5EF9054449A5C
    base=https://geo.mirror.pkgbuild.com/iso/2026.12.01
    archive=archlinux-bootstrap-2026.12.01-x86_64.tar.zst
    sum=9aae9261f3cbbbec396f73ca0173834f0f451e33679ad753f1a80a0dec7eeb0c ;;
 *) exit 2;;
esac
mkdir -p "build/guests/$1"
cd "build/guests/$1"
export GNUPGHOME="$PWD/signatures"
mkdir -pm700 "$GNUPGHOME"
fetch() {
    curl --proto '=https' --proto-redir '=https' -fsSL --retry 2 --max-time 250 "$1" -o "$2.part"
    mv -T "$2.part" "$2"
}
if [ ! -s "$archive" ] || ! echo "$sum  $archive"|sha256sum --check --status -; then
    fetch "$base/$archive" "$archive"
fi
echo "$sum  $archive"|sha256sum --check -
if [ "$1" = "fedora45" ];then
    if [ ! -s CHECKSUM ];then fetch "$base/Fedora-Container-45-1.4-x86_64-CHECKSUM" CHECKSUM;fi
    if [ ! -s fedora.gpg ];then fetch https://fedoraproject.org/fedora.gpg fedora.gpg;fi
    gpgv --keyring "$PWD/fedora.gpg" --status-fd 1 CHECKSUM > verified
    grep -Fx "SHA256 ($archive) = $sum" CHECKSUM
else
    if [ ! -s arch.sig ]; then fetch "$base/$archive.sig" arch.sig;fi
    if [ ! -s pierre.gpg ];then
        if fetch "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x$key" pierre.asc;then
            gpg --batch --dearmor -o pierre.gpg pierre.asc
        else
            gpg --batch --auto-key-locate clear,wkd --locate-external-key pierre@archlinux.org
            gpg --export "$key" > pierre.gpg
        fi
    fi
    gpgv --keyring "$PWD/pierre.gpg" --status-fd 1 arch.sig "$archive" > verified
fi
grep '^\[GNUPG:\] VALIDSIG ' verified |grep "$key\$"
printf '%s\n' "$sum  $archive" > verified.sha256
