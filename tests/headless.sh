#!/usr/bin/env bash
# Run from the checkout with the tools in the Nix dev shell.
set -eu
export XDG_RUNTIME_DIR="$(mktemp -d)"
export XDG_CONFIG_HOME="$XDG_RUNTIME_DIR/config"
export HOME="$XDG_RUNTIME_DIR/home"
mkdir -p "$XDG_CONFIG_HOME" "$HOME"
chmod 700 "$XDG_RUNTIME_DIR"
session_pid=''
cleanup() {
    if [[ -n "$session_pid" ]]; then
        kill "$session_pid" 2>/dev/null || true
        wait "$session_pid" 2>/dev/null || true
    fi
    rm -rf -- "$XDG_RUNTIME_DIR"
}
trap cleanup EXIT
export NO_AT_BRIDGE=1
make --silent install PREFIX="$HOME/.local"
export PATH="$HOME/.local/bin:$PATH"
if [[ "$TEST_MODE" == wayland ]]; then
    unset WAYLAND_DISPLAY DISPLAY SWAYSOCK
    export WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=2 WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
    printf '%s\n' 'output * mode 800x600' 'output * bg #101010 solid_color' 'seat * hide_cursor 100' > "$XDG_RUNTIME_DIR/sway.conf"
    sway -c "$XDG_RUNTIME_DIR/sway.conf" > "$XDG_RUNTIME_DIR/sway.log" 2>&1 &
    session_pid=$!
    for _ in {1..100}; do
        sockets=("$XDG_RUNTIME_DIR"/sway-ipc.*.sock)
        [[ -S "${sockets[0]}" ]] && break
        if ! kill -0 "$session_pid" 2>/dev/null; then cat "$XDG_RUNTIME_DIR/sway.log"; exit 1; fi
        sleep 0.1
    done
    export SWAYSOCK="${sockets[0]}"
    export WAYLAND_DISPLAY="$(find "$XDG_RUNTIME_DIR" -maxdepth 1 -name 'wayland-*' -type s -printf '%f\n' | head -1)" GDK_BACKEND=wayland
else
    export GDK_BACKEND=x11
    xcompmgr -n >"$XDG_RUNTIME_DIR/xcompmgr.log" 2>&1 &
    session_pid=$!
fi
python3 tests/desktop_session.py
