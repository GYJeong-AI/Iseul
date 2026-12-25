#!/bin/bash
# No host paths are writable in this namespace apart from the guest root.
# Package fetching uses the network. Unpacking runs offline.
set -euo pipefail
case "$1" in arch|fedora45) ;; *) exit 2;; esac
case "$2" in probe|fetch|unpack|status|indexes) ;; *) exit 2;; esac
cd "$(dirname "$0")/.."
base=$PWD/build/guests/$1
test -f "$base/verified.sha256"
staged=$base/root
cache=()
if [ "${3:-}" = flat ];then
    test "$1" = fedora45
    test "$2" != fetch
    staged=$base/flat
    cache=(--ro-bind "$base/root/var/cache/libdnf5" /var/cache/libdnf5)
fi
test "$staged" = "$(realpath "$staged")"
test -e "$staged/usr/bin/bash"
net=()
if [ "$2" = fetch ]; then net=(--share-net --ro-bind /etc/resolv.conf /etc/resolv.conf); fi
bwrap --unshare-all --uid 0 --gid 0 --die-with-parent --new-session \
    --bind "$staged" / "${cache[@]}" --proc /proc --dev /dev --tmpfs /tmp --tmpfs /run \
    --dir /run/dbus --dir /run/lock --ro-bind "$PWD/tests/distro_inside.sh" /tmp/inside.sh \
    "${net[@]}" --chdir /tmp --clearenv --setenv PATH /usr/sbin:/usr/bin:/bin --setenv HOME /root \
    --setenv LANG C.UTF-8 --setenv SYSTEMD_OFFLINE 1 --setenv container bwrap \
    /usr/bin/bash /tmp/inside.sh "$@"
