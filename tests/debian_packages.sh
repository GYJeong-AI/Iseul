#!/bin/bash
# Fetch distribution-signed packages without running postinsts or changing the
# GNOME, Firefox or package-manager configuration of the user.
set -eu -o pipefail
cd "$(dirname "$0")/.."
guest=$(realpath ../background/artifacts/optimization-v15/compat/debian13/rootfs)
test -f "$guest/usr/share/keyrings/debian-archive-keyring.pgp"
grep -q 'VERSION_CODENAME=trixie' "$guest/etc/os-release"
mkdir -p build/guests/debian13
cd build/guests/debian13
mkdir -p files/partial lists/partial empty state
trust="$guest/usr/share/keyrings/debian-archive-keyring.pgp"
printf 'deb [arch=amd64 signed-by=%s] https://deb.debian.org/debian trixie main\n' "$trust" > debian.list
printf 'deb [arch=amd64 signed-by=%s] https://deb.debian.org/debian-security trixie-security main\n' "$trust" >> debian.list
cp "$guest/var/lib/dpkg/status" state/status
cat > isolated.conf <<CONFIG
Dir::Etc::main "-";
Dir::Etc::parts "$PWD/empty";
Dir::Etc::sourcelist "$PWD/debian.list";
Dir::Etc::sourceparts "$PWD/empty";
Dir::Etc::trusted "-";
Dir::Etc::trustedparts "$PWD/empty";
Dir::State "$PWD/state";
Dir::State::status "$PWD/state/status";
Dir::State::lists "$PWD/lists";
Dir::Cache "$PWD";
Dir::Cache::archives "$PWD/files";
Dir::Cache::pkgcache "";
Dir::Cache::srcpkgcache "";
Dir::Log "$PWD";
Acquire::Languages "none";
Acquire::Retries "2";
Acquire::https::Timeout "35";
APT::Architecture "amd64";
APT::Install-Recommends "false";
CONFIG
export APT_CONFIG="$PWD/isolated.conf"
mode=$1
shift
case "$mode" in
 index) apt-get update > update.log 2>&1 || { tail -15 update.log; exit 1; }
        apt-cache policy firefox-esr gnome-shell xvfb | head -26 ;;
 fetch) test "$#" -gt 0
        apt-get --yes --download-only install "$@" > fetch.log 2>&1 || { tail -15 fetch.log; exit 1; }
        tail -3 fetch.log ;;
 info) apt-get --simulate --no-remove install "$@" | tail -19 ;;
 *) exit 2 ;;
esac
