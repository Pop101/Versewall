import json
import math
import signal
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk

from .core import Settings, settings_path
from .media import Players
from .provider import Fetcher
from .render import Wallpaper, backend, outputs
from .settings import Preferences

APP_ID = "io.github.Pop101.Versewall"
BRIDGE = APP_ID + ".Renderer"
BRIDGE_PATH = "/io/github/Pop101/Versewall/Renderer"
BRIDGE_XML = f"""<node><interface name="{BRIDGE}">
  <method name="Snapshot"><arg type="s" direction="out"/></method>
  <signal name="Changed"><arg type="s"/></signal>
</interface></node>"""


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.add_main_option("background", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             "Start the wallpaper without opening settings", None)
        self.settings = Settings.load(settings_path())
        self.prefs = None
        self.windows_by_output = {}
        self.outputs = []
        self.mode = ""
        self.lines = ()
        self.playback = self.track = self.result = None
        self.expires = 0
        self.timer = self.layout_idle = 0
        self.surface_specs = {}
        self.state = "{}"
        self.save_error = ""

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        GLib.set_application_name("Versewall")
        self.bus = self.get_dbus_connection()
        self.bridge_info = Gio.DBusNodeInfo.new_for_xml(BRIDGE_XML)
        self.bus.register_object(BRIDGE_PATH, self.bridge_info.interfaces[0], self.bridge_call, None, None)
        self.display = Gdk.Display.get_default()
        screen = self.display.get_default_screen()
        for obj, names in [(self.display, ("monitor-added", "monitor-removed")),
                           (screen, ("monitors-changed", "size-changed", "composited-changed"))]:
            for name in names:
                obj.connect(name, self.schedule_layout)
        self.rebuild()
        self.fetcher = Fetcher(lambda *args: GLib.idle_add(self.got_result, *args))
        self.players = Players(self.bus, lambda p: GLib.idle_add(self.got_playback, p))
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, self.quit)

    def bridge_call(self, bus, sender, path, iface, method, args, invocation):
        invocation.return_value(GLib.Variant("(s)", (self.state,)))

    def do_command_line(self, command):
        if not command.get_options_dict().contains("background"):
            self.activate()
        return 0

    def do_activate(self):
        if self.prefs is None:
            self.prefs = Preferences(self)
            self.prefs.connect("destroy", lambda _: setattr(self, "prefs", None))
            self.prefs.show_all()
        self.render()
        self.prefs.present()

    def configure(self, settings):
        self.settings = settings
        try:
            settings.save(settings_path())
            self.save_error = ""
        except OSError as exc:
            self.save_error = f"Couldn’t save preferences: {exc.strerror}"
        self.rebuild()

    def schedule_layout(self, *args):
        if not self.layout_idle:
            self.layout_idle = GLib.idle_add(self.rebuild)

    def rebuild(self):
        self.layout_idle = 0
        self.mode = backend(self.display)
        self.outputs = outputs(self.display)
        chosen = self.chosen()
        specs = {o.key: (self.mode, o.monitor, o.geometry.x, o.geometry.y,
                         o.geometry.width, o.geometry.height) for o in chosen
                 if self.mode in ("x11", "wayland")}
        for key, old in self.surface_specs.items():
            if specs.get(key) != old:
                self.windows_by_output.pop(key).destroy()
        for output in chosen:
            if output.key in specs and output.key not in self.windows_by_output:
                self.windows_by_output[output.key] = Wallpaper(output, self.mode, self.settings)
        self.surface_specs = specs
        if self.prefs:
            self.prefs.update_outputs()
        self.render()
        return False

    def chosen(self):
        return [o for o in self.outputs if self.settings.monitor in ("*", o.key)]

    def got_playback(self, playback):
        self.playback = playback
        track = playback.track if playback and playback.status != "Stopped" else None
        if track and not (track.title and track.artist):
            track = None
        if track != self.track or (track and self.result and time.monotonic() >= self.expires):
            self.track, self.result = track, None
            if track:
                self.fetcher.request(track)
        self.render()
        return False

    def got_result(self, track, expiry, result):
        if track == self.track:
            self.expires, self.result = expiry, result
            self.render()
        return False

    def on_cue(self):
        self.timer = 0
        self.render()
        return False

    def render(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        lines = ()
        p = self.playback
        if not p or p.status == "Stopped":
            status = "Waiting for a music player"
        elif p.status == "Paused":
            status = "Paused"
        elif not self.track:
            status = "The player hasn’t supplied a title and artist"
        elif p.position is None:
            status = "The player hasn’t supplied a playback position"
        elif self.result is None:
            status = "Looking up timed lyrics…"
        else:
            status = self.result.message
            if self.result.lyrics:
                now = p.at(time.monotonic())
                lines, deadline = self.result.lyrics.frame(now, self.settings.lines)
                if self.track.duration:
                    if now >= self.track.duration:
                        lines, deadline = (), None
                    elif deadline is None or deadline > self.track.duration:
                        deadline = self.track.duration
                if deadline is not None and p.rate > 0:
                    ms = math.ceil((deadline - now) * 1000 / p.rate)
                    self.timer = GLib.timeout_add(max(1, min(ms, 2**31 - 1)), self.on_cue)
        changed_style = getattr(self, "_style", None) != self.settings
        self._style = self.settings
        self.lines = lines
        for window in self.windows_by_output.values():
            window.canvas.settings = self.settings
            window.canvas.show_lines(lines)
            if changed_style:
                window.canvas.queue_draw()
        # GNOME Shell owns its wallpaper actors. Send a new snapshot only on change.
        state = json.dumps({"lines": lines if self.mode == "shell" else (),
                            "outputs": [[o.geometry.x, o.geometry.y] for o in self.chosen()],
                            "color": self.settings.color, "size": self.settings.size,
                            "fade": self.settings.fade_ms})
        if state != self.state:
            self.state = state
            self.bus.emit_signal(None, BRIDGE_PATH, BRIDGE, "Changed", GLib.Variant("(s)", (state,)))
        if self.prefs:
            if self.track:
                status = f"{self.track.artist} — {self.track.title}\n{status}"
            if self.mode == "shell":
                status += "\nWallpaper rendering requires layer shell or the bundled GNOME extension."
            elif self.mode == "unavailable":
                status += "\nEnable desktop compositing to draw transparent lyrics."
            if self.save_error:
                status += "\n" + self.save_error
            self.prefs.status.set_text(status)


def main():
    return App().run(sys.argv)
