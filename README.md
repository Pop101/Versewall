# Versewall

Time-synced lyrics on your Wayland wallpaper. Built for Hyprland and works with Quickshell wallpapers.

![Versewall’s Roll animation on the desktop](.github/versewall.gif)

## Overview

Versewall reads playback from MPRIS players such as Spotify and matches the recording in LRCLIB. Lyrics appear on every monitor by default.

Open **Versewall** from the app menu to choose a monitor, font, text color, size and line count. The default font is Inter Medium, included in the Nix package. The font picker lists installed families and styles. Changes apply to the preview and wallpaper immediately. Closing settings leaves lyrics running.

**Animation** offers Fade (default), Roll, Wipe, Slide and Zoom. Roll shows the current and next line and moves the next lyric up as it becomes current. Wipe reveals lyrics left to right, Slide moves the lyric block up, and Zoom scales it up as it appears. Use **Replay preview** to compare effects and **Transition duration** to adjust speed. A duration of 0 ms switches lyrics instantly.

## Technologies

- [Hyprland](https://hypr.land/) and [Quickshell](https://quickshell.org/)
- [GTK Layer Shell](https://github.com/wmww/gtk-layer-shell) for click-through lyrics above Quickshell’s background layer
- [MPRIS](https://specifications.freedesktop.org/mpris/latest/) for playback and [LRCLIB](https://lrclib.net/docs) for synced lyrics

## Setup

From a checkout on Nix, run `nix run .`. Use `nix build` to build the package or `nix profile install .` to install the command and app-menu entry.

On other distributions, install Python 3.10+, GTK 3, PyGObject with Cairo, and the gtk-layer-shell introspection bindings. Install Inter for the same default typography. From the checkout, run `python3 -m versewall`. To install the `versewall` command in a virtual environment, create it with `python3 -m venv --system-site-packages .venv` and run `.venv/bin/pip install .`.

### Start at login

For Hyprland Lua configs, add this to `hyprland.lua` with `versewall` on your session’s PATH.

```lua
hl.on("hyprland.start", function()
    hl.exec_cmd("versewall --background")
end)
```

For Hyprland configs using hyprlang, add `exec-once = versewall --background`. If you manage your desktop with Omanix, import `homeManagerModules.omanix` from the Versewall flake and set `services.versewall.enable = true`.
