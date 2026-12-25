#!/bin/bash
set -eu
guest=${1:-/tmp/dwn-toolchain/noble/root}
for mode in plain named instantiate; do
    echo "$mode"
    bwrap --unshare-all --die-with-parent --new-session --ro-bind "$guest" / \
        --dev /dev --proc /proc --tmpfs /run --tmpfs /tmp --ro-bind "$PWD/tests/unix_types.js" /tmp/case.js \
        --chdir /tmp --clearenv --setenv LANG C.UTF-8 --setenv PATH /usr/bin:/bin --setenv HOME /tmp \
        gjs -m /tmp/case.js "$mode" 2>&1
done
