#!/bin/bash
# Rebuild an Ubuntu userspace for intermediate GNOME versions from the signed
# package list. Unpack only, never run package maintainer scripts on the host.
set -euo pipefail
case "$1" in oracular|questing) ;; *) exit 2 ;; esac
cd "$(dirname "$0")/.."
base="$PWD/build/guests/$1"
test "$base" = "$(realpath "$base")" && test "$base/root" = "$(realpath "$base/root")"
grep -q 'Download complete' "$base/download.log"
(
    cd "$base"
    test ! -s root/var/lib/dpkg/status
    # Match the packages actually unpacked to the downloaded package indexes.
    APT_CONFIG="$PWD/isolated.conf" apt-cache dumpavail |
    python3 -B -c '
import hashlib,sys
from pathlib import Path
index={line[8:].strip() for line in sys.stdin if line.startswith("SHA256: ")}
expected=int(next(line for line in Path("uris.log").read_text().splitlines() if "newly installed" in line).split()[2])
files=list(Path("files").glob("*.deb"))
assert expected==len(files),(expected,len(files))
out=[]
for deb in files:
    with deb.open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
    if digest not in index:raise ValueError("Not in signed archive "+deb.name)
    out.append(digest+"  "+deb.as_posix())
Path("debs.sha256").write_text("\n".join(sorted(out))+"\n")
print(len(out),"checked package hashes")'
)
exec bwrap --unshare-all --die-with-parent --new-session --ro-bind /usr /usr \
    --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
    --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$base/files" /debs --bind "$base/root" /guest \
    --chdir /guest --clearenv --setenv LANG C.UTF-8 --setenv PATH /usr/bin:/bin \
    --setenv HOME /tmp /bin/bash -ec '
    set -o pipefail
    mkdir -p usr/{bin,sbin,lib,lib64} etc var/{log,tmp} run
    for d in bin sbin lib lib64; do if [ ! -e "$d" ]; then ln -s usr/"$d" "$d";fi; done
    count=0
    for p in /debs/*.deb;do
        dpkg-deb --fsys-tarfile "$p" | tar --keep-directory-symlink --no-same-owner -xf - -C /guest
        count=$((count+1))
        if (( count % 150 == 0 )); then echo "$count extracted"; fi
    done
    for name in passwd group;do
        if [ ! -f etc/"$name" ]; then cp "usr/share/base-passwd/$name.master" "etc/$name"; fi
    done
    if [ ! -e bin/sh ];then ln -s dash bin/sh;fi
    if [ ! -e etc/os-release ];then ln -s ../usr/lib/os-release etc/os-release;fi
    if [ ! -e etc/localtime ];then ln -s ../usr/share/zoneinfo/Etc/UTC etc/localtime;fi
    if [ ! -e usr/bin/python3 ];then
        set -- usr/bin/python3.[0-9][0-9]
        test "$#" = 1 && ln -s "$(basename "$1")" usr/bin/python3
    fi
    echo "$count" > etc/dwn-apt-extracted
    grep VERSION_CODENAME usr/lib/os-release
    test -e usr/bin/bash
    test -e usr/bin/gnome-shell
'
