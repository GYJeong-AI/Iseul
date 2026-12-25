#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
protocol=${1:-/usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml}
test -f "$protocol"
mkdir -p build/wayland-test
wayland-scanner client-header "$protocol" build/wayland-test/xdg-shell.h
wayland-scanner private-code "$protocol" build/wayland-test/xdg-shell.c
cc -O2 -Werror -Wall -Wextra -Ibuild/wayland-test tests/wayland_card.c build/wayland-test/xdg-shell.c -o build/wayland-test/client $(pkg-config --cflags --libs wayland-client)
