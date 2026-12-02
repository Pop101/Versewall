#!/usr/bin/env bash
# Run from the checkout with the tools in the Nix dev shell.
set -eu
export VERSEWALL_BIN="${1:-$PWD/result/bin/versewall}"
test -x "$VERSEWALL_BIN"
export XDG_RUNTIME_DIR="$(mktemp -d /tmp/vw.XXXXXX)"
export XDG_CONFIG_HOME="$XDG_RUNTIME_DIR/config"
mkdir -p "$XDG_CONFIG_HOME"

unset WAYLAND_DISPLAY DISPLAY SWAYSOCK
export NO_AT_BRIDGE=1 GDK_BACKEND=wayland
export WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=2 WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
printf '%s\n' 'output * mode 800x600' 'output HEADLESS-1 scale 2' 'output * bg #101010 solid_color' 'seat * hide_cursor 100' > "$XDG_RUNTIME_DIR/sway.conf"
sway -c "$XDG_RUNTIME_DIR/sway.conf" > "$XDG_RUNTIME_DIR/sway.log" 2>&1 &
session_pid=$!
cleanup() {
    kill "$session_pid" 2>/dev/null || true
    wait "$session_pid" 2>/dev/null || true
    rm -rf -- "$XDG_RUNTIME_DIR"
}
trap cleanup EXIT
for _ in {1..100}; do
    sockets=("$XDG_RUNTIME_DIR"/sway-ipc.*.sock)
    displays=("$XDG_RUNTIME_DIR"/wayland-*)
    [[ -S "${sockets[0]}" && -S "${displays[0]}" ]] && break
    if ! kill -0 "$session_pid" 2>/dev/null; then cat "$XDG_RUNTIME_DIR/sway.log"; exit 1; fi
    sleep 0.1
done
export SWAYSOCK="${sockets[0]}" WAYLAND_DISPLAY="${displays[0]##*/}"
python3 tests/desktop_session.py
