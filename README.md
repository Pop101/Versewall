# Versewall

Versewall fades the current lyric onto your Linux wallpaper. The next line sits underneath in smaller type. Open **Versewall** from the app launcher to choose a display, text color, type size, fade duration, and how many lines to show. Changes apply immediately. Closing settings leaves lyrics running.

![Versewall fading between lines over Cerebrate’s mountain wallpaper](docs/versewall.gif)

By default, lyrics appear on every connected monitor, including monitors added during playback. Selecting one display keeps the preference when it disconnects. Versewall follows play, pause, track changes and seeks from MPRIS players such as Spotify and VLC. It reads the local playback position and requests timed lyrics from LRCLIB using the title, artist and, when available, album and duration. The wallpaper stays clear during pauses, timed instrumental breaks, and recordings without synchronized lyrics. [MPRIS specification](https://specifications.freedesktop.org/mpris/latest/Player_Interface.html) · [LRCLIB API](https://lrclib.net/docs)

## Run on Cerebrate or another Nix system

Run these commands from your graphical session using an SSH key with access to the private repository.

```sh
git clone git@github.com:Pop101/versewall.git
cd versewall
nix run .
```

The default package includes Python, GTK 3, Cairo and the Wayland layer-shell bindings. The flake exposes packages for x86-64 and ARM64 Linux. Use `nix build .` to build the launcher at `./result/bin/versewall`, or `nix run . -- --background` to start it silently.

### Start with Omanix

Cerebrate configures its Omanix desktop through Home Manager. Add Versewall to the existing `inputs` block of Cerebrate’s `flake.nix`.

```nix
versewall.url = "git+ssh://git@github.com/Pop101/versewall.git";
```

Enable the service by adding both entries to the existing `home-manager.users.${username}.imports` list in `mkDesktop`.

```nix
inputs.versewall.homeManagerModules.omanix
{ services.versewall.enable = true; }
```

Rebuild Cerebrate with your usual workflow and log in. This uses Versewall’s locked GTK dependencies. The module installs the launcher and adds `versewall --background` to `omanix.hyprland.extraAutostart`. Lyrics sit on Hyprland’s bottom layer above the wallpaper and beneath ordinary windows. On a different Home Manager desktop that starts `graphical-session.target`, use `homeManagerModules.default` for a systemd user service. [Cerebrate flake](https://github.com/Pop101/Cerebrate/blob/main/flake.nix)

## Install on other Linux distributions

Use Python 3.10 or newer, PyGObject with Cairo support, GTK 3, and GNU Make. Wayland desktops with layer shell also need gtk-layer-shell and its introspection bindings. These commands install the dependencies and Versewall on Debian or Ubuntu.

```sh
sudo apt install make python3-gi python3-gi-cairo python3-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1
make install PREFIX="$HOME/.local"
~/.local/bin/versewall
```

Keep `~/.local/bin` on the graphical session’s `PATH` for app-launcher and autostart entries. For a system-wide installation, run `sudo make install`. The Makefile also accepts `DESTDIR` for distribution packaging.

| Desktop session | Wallpaper integration |
| --- | --- |
| Hyprland, Sway and layer-shell-capable Wayland desktops such as KDE Plasma | A transparent, click-through bottom-layer surface on each selected output. |
| Composited X11 | A click-through window requests the below-normal stacking level and appears on all workspaces. Final stacking depends on the window manager. |
| GNOME on Wayland | Enable the included **Versewall** GNOME Shell extension after installing. The extension draws lyrics in the shell’s background group. |
| Other Wayland compositors | Settings open normally. Wallpaper rendering requires layer-shell support or a shell-specific integration. |

For GNOME Shell 45–51, log out and back in after installation, then run `gnome-extensions enable versewall@pop101.github.io`. On desktops supporting XDG Autostart, copy the supplied entry to start lyrics at login.

```sh
install -Dm644 data/versewall-autostart.desktop "$HOME/.config/autostart/versewall.desktop"
```

## Playback and settings

- **Visible lines** counts the current line. Set it to 1 for just that line, or up to 5 to see the next four. A blank timed cue ends the preview of the current passage.
- **Display** defaults to all monitors. Versewall uses the connector reported by GTK when available. Drivers exposing identical display names use numbered entries.
- **Color, size and fade** apply to every selected monitor. Set the fade to 0 ms for immediate transitions. The sample in settings works without a player or network connection.
- The bottom of settings shows the current track and lookup status. If several players are open, Versewall prefers one that is playing and retains it while it stays eligible.
- Preferences live in `$XDG_CONFIG_HOME/versewall/settings.json` (normally `~/.config/versewall/settings.json`). Lyric lookups use an in-memory cache. A temporary network error is retried while the track remains active.
- Choose **Quit Versewall** to stop both the wallpaper and the settings window.

## Test

```sh
make check
nix develop
TEST_MODE=wayland dbus-run-session -- bash tests/headless.sh
TEST_MODE=x11 dbus-run-session -- xvfb-run -a -s '-screen 0 800x600x24' bash tests/headless.sh
```

The desktop tests run against a fixture MPRIS player on a private session bus and a deterministic LRCLIB response. They sample rendered pixels, reopen settings through the installed launcher, change preferences, and exercise cue transitions, seeking and pausing. The Wayland test starts with two outputs and hot-plugs a third. The animation above is a compositor recording using sample lyrics and [Cerebrate’s wallpaper](https://github.com/Pop101/Cerebrate/blob/main/wallpapers/3.svg).
