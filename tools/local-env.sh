#!/usr/bin/env bash
# Optional relocated Ubuntu .debs. Official binaries on PATH need no changes.
set -eu
if [ -n "${DWN_SDK:-}" ]; then
    rust_lib="$DWN_SDK/usr/lib/rust-1.93/bin"
    arch_lib="$DWN_SDK/usr/lib/$(gcc -dumpmachine)"
    export PATH="$rust_lib:$DWN_SDK/usr/bin:$PATH"
    export LD_LIBRARY_PATH="$arch_lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export PKG_CONFIG_PATH="$arch_lib/pkgconfig"
    export PKG_CONFIG_SYSROOT_DIR="$DWN_SDK"
    export CARGO_HOME="$DWN_SDK/../cargo"
fi
exec "$@"
