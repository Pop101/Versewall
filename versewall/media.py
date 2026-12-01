"""Read MPRIS snapshots and re-anchor the playback clock after player signals."""

import math
import threading
import time

from gi.repository import Gio, GLib

from .core import Playback, Track

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
DBUS = "org.freedesktop.DBus"
PROPS = "org.freedesktop.DBus.Properties"


class Players:
    def __init__(self, bus, deliver):
        self.bus = bus
        self.deliver = deliver
        self.wake = threading.Event()
        self.preferred = ""
        for interface, signal, path in [(DBUS, "NameOwnerChanged", "/org/freedesktop/DBus"),
                                        (PROPS, "PropertiesChanged", PATH), (PLAYER, "Seeked", PATH)]:
            bus.signal_subscribe(None, interface, signal, path, None, Gio.DBusSignalFlags.NONE, self.changed)
        threading.Thread(target=self.run, name="mpris", daemon=True).start()

    def changed(self, bus, sender, path, iface, signal, args):
        if signal == "NameOwnerChanged" and not args.get_child_value(0).get_string().startswith(PREFIX):
            return
        self.wake.set()

    def call(self, name, path, iface, method, args=None):
        return self.bus.call_sync(name, path, iface, method, args, None,
                                  Gio.DBusCallFlags.NO_AUTO_START, 900, None).unpack()[0]

    def read(self, name):
        data = self.call(name, PATH, PROPS, "GetAll", GLib.Variant("(s)", (PLAYER,)))
        measured = time.monotonic()
        meta = data.get("Metadata", {})
        artists = meta.get("xesam:artist") or []
        artist = artists if isinstance(artists, str) else ", ".join(artists)
        title = meta.get("xesam:title", "")
        track = Track(title, artist, meta.get("xesam:album", ""), round(meta.get("mpris:length", 0) / 1e6))
        pos = data.get("Position")
        if pos is None and data.get("PlaybackStatus") == "Playing":
            try:
                pos = self.call(name, PATH, PROPS, "Get", GLib.Variant("(ss)", (PLAYER, "Position")))
                measured = time.monotonic()
            except GLib.Error:
                pass
        rate = data.get("Rate", 1.0)
        return Playback(name, track, str(meta.get("mpris:trackid", "")), data.get("PlaybackStatus", "Stopped"),
                        pos / 1e6 if pos is not None else None,
                        rate if math.isfinite(rate) else 1.0, measured)

    def run(self):
        while True:
            self.wake.clear()
            candidates = []
            try:
                names = self.call(DBUS, "/org/freedesktop/DBus", DBUS, "ListNames")
                for name in sorted(n for n in names if n.startswith(PREFIX)):
                    try:
                        candidates.append(self.read(name))
                    except (GLib.Error, TypeError, ValueError, AttributeError):
                        continue
            except GLib.Error:
                pass
            rank = {"Playing": 2, "Paused": 1}
            best = max(candidates, default=None, key=lambda p: (rank.get(p.status, 0),
                       bool(p.track.artist and p.track.title), p.player == self.preferred))
            self.preferred = best.player if best else ""
            self.deliver(best)
            self.wake.wait(3 if best else 15)
