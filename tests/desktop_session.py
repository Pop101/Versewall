"""Run on an isolated D-Bus and test display. See tests/headless.sh."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from dataclasses import replace
from unittest.mock import patch

import cairo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from versewall.app import App
from versewall.core import ANIMATIONS, Settings, settings_path
from versewall.font_browser import FontBrowser
from versewall.fonts import FAVORITE_GROUPS, GENERIC_FAMILIES, font_key
from versewall.media import PATH, PLAYER, PROPS
from versewall.render import font_description, line_layout, transition
from gi.repository import GdkPixbuf, Gio, GLib, Gtk

XML = f"""<node><interface name="{PLAYER}">
  <property name="PlaybackStatus" type="s" access="read"/>
  <property name="Metadata" type="a{{sv}}" access="read"/>
  <property name="Position" type="x" access="read"/>
  <property name="Rate" type="d" access="read"/>
  <signal name="Seeked"><arg type="x"/></signal></interface></node>"""
app = App()
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
info = Gio.DBusNodeInfo.new_for_xml(XML)
metadata = {"xesam:title": GLib.Variant("s", "Fixture"),
            "xesam:artist": GLib.Variant("as", ["Versewall"]),
            "mpris:trackid": GLib.Variant("o", "/test/1")}
position = 0
started = 0
status = "Playing"
queries = []
errors = []


def prop(conn, sender, path, iface, key):
    now = position + (time.monotonic() - started if started and status == "Playing" else 0)
    return {"PlaybackStatus": GLib.Variant("s", status), "Rate": GLib.Variant("d", 1.0),
            "Position": GLib.Variant("x", round(now * 1e6)), "Metadata": GLib.Variant("a{sv}", metadata)}[key]


def response(request, timeout):
    queries.append(request.full_url)
    lyrics = ("[00:00]New recording" if "track_name=Encore" in request.full_url
              else "[00:00]First line\n[00:09]Second line\n[00:15]Third line")
    return io.BytesIO(json.dumps({"syncedLyrics": lyrics}).encode())


def wait(check, description, seconds=8):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        yield
    raise AssertionError(description)


def capture(output):
    geom = output.geometry
    outputs = json.loads(subprocess.check_output(["swaymsg", "-t", "get_outputs", "-r"]))
    name = next(o["name"] for o in outputs if o["rect"]["x"] == geom.x and o["rect"]["y"] == geom.y)
    path = Path(os.environ["XDG_RUNTIME_DIR"]) / (name + ".png")
    subprocess.run(["grim", "-o", name, str(path)], check=True)
    return GdkPixbuf.Pixbuf.new_from_file(str(path))


def ink(output):
    image = capture(output)
    pixels = image.get_pixels()
    stride, channels = image.get_rowstride(), image.get_n_channels()
    top = image.get_height() // 2
    return sum(pixels[y * stride + x * channels] > 150
               for y in range(top, image.get_height(), 2) for x in range(0, image.get_width(), 2))


def preview_frame(preview, progress):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, preview.get_allocated_width(), preview.get_allocated_height())
    elapsed = progress * preview.settings.fade_ms / 1000
    with patch("versewall.render.time.monotonic", return_value=preview.started + elapsed):
        preview.paint(preview, cairo.Context(surface))
    surface.flush()
    return bytes(surface.get_data())


def check_stable_wrap(preview):
    original = preview.settings
    preview.settings = replace(original, font="Monospace", size=60, fade_ms=1000)
    layout_width = preview.get_allocated_width() * 0.91
    size = preview.settings.size * 0.53
    cr = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
    font = font_description(preview.settings.font)
    # Find a cue the old renderer would display on one line before promotion,
    # then wrap at full size. Calculate it from the installed monospace font.
    for words in range(1, 50):
        cue = " ".join(["river"] * words)
        full = line_layout(cr, cue, font, size, layout_width)
        upcoming = line_layout(cr, cue, font, size * 0.72, layout_width)
        if full.get_line_count() == 2 and upcoming.get_line_count() == 1:
            break
    else:
        raise AssertionError("could not construct a lyric at the wrap threshold")

    with patch("versewall.render.line_layout", wraps=line_layout) as shape:
        preview.show_lines(("First", cue), animate=False)
        preview_frame(preview, 1.1)
        layout = preview.layouts[cue]
        assert layout.get_line_count() == 2
        serial = layout.get_serial()
        for animation in ANIMATIONS:
            preview.settings = replace(preview.settings, animation=animation)
            preview.show_lines(("First", cue), animate=False)
            preview.show_lines((cue, "Third"))
            for progress in (0.0, 0.25, 0.5, 0.75, 1.1):
                preview_frame(preview, progress)
                assert preview.layouts[cue] is layout and layout.get_serial() == serial
        assert sum(call.args[1] == cue for call in shape.call_args_list) == 1

    preview.settings = replace(preview.settings, size=14)
    preview_frame(preview, 0.25)
    assert not preview.old and not preview.started
    assert preview.layouts[cue].get_line_count() == 1
    preview.settings = original


def choose_font(prefs):
    chosen = []

    def select():
        browser = next(window for window in Gtk.Window.list_toplevels() if isinstance(window, FontBrowser))
        try:
            installed = {font_key(family.get_name()) for family in browser.get_pango_context().list_families()
                         if family.list_faces()} - GENERIC_FAMILIES
            assert {font_key(row[1]) for row in browser.fonts} == installed
            assert {font_key(row[1]) for row in browser.fonts if row[0]} == installed & FAVORITE_GROUPS.keys()
            stars = [bool(row[0]) for row in browser.fonts]
            assert stars == sorted(stars, reverse=True)
            for group in ("serif", "sans", "script"):
                browser.group_buttons[group].set_active(True)
                assert all(row[3] == group for row in browser.filtered)
            browser.search.set_text("no matching font 9874")
            assert len(browser.filtered) == 0 and browser.get_font() is None
            name, group = next((row[1], row[3]) for row in browser.fonts
                               if row[1] != browser.selected_font.get_family())
            browser.group_buttons[group].set_active(True)
            browser.search.set_text(name.upper())
            assert all(all(font_key(word) in font_key(row[1]) for word in name.split()) for row in browser.filtered)
            row = next(row for row in browser.filtered if row[1] == name)
            browser.tree.get_selection().select_iter(row.iter)
            assert browser.get_font().get_family() == name
            chosen.append(browser.get_font().to_string())
            browser.response(Gtk.ResponseType.OK)
        except Exception:
            errors.append(traceback.format_exc())
            browser.response(Gtk.ResponseType.CANCEL)
        return False

    GLib.idle_add(select)
    prefs.font.clicked()
    assert chosen, "font browser did not return a selection"
    return chosen[0]


def steps():
    global position, status, started
    yield from wait(lambda: app.layer_shell and len(app.windows_by_output) == 2, "two wallpaper surfaces")
    assert app.prefs is None
    yield from wait(lambda: app.lines == ("First line", "Second line"), "first and upcoming lyric")
    yield from wait(lambda: all(ink(o) > 30 for o in app.outputs), "visible text on every output")
    assert {window.canvas.get_scale_factor() for window in app.windows_by_output.values()} == {1, 2}
    assert len(queries) == 1
    before = [("First", 0, 1, 1), ("Second", 45, 0.72, 0.62)]
    after = [("Second", 0, 1, 1), ("Third", 45, 0.72, 0.62)]
    moving = [row for row in transition(before, after, 0.5, 36, "roll") if row[0] == "Second"]
    assert moving == [("Second", 22.5, 0.86, 0.81)]
    assert all(row[3] == 0 for row in transition(before, after, 0.5, 36, "fade"))
    child = subprocess.Popen([os.environ["VERSEWALL_BIN"]])
    yield from wait(lambda: app.prefs is not None and child.poll() == 0, "settings activation")
    yield from wait(lambda: app.prefs.preview.get_allocated_width() >= 320, "preview layout")
    check_stable_wrap(app.prefs.preview)
    app.prefs.update_preview()
    app.prefs.hide()
    target = app.outputs[-1]
    yield
    default_pixels = capture(target).get_pixels()
    selected_font = choose_font(app.prefs)
    assert app.settings.font == selected_font and app.settings.size == 36
    assert app.prefs.preview.settings.font == app.settings.font
    yield from wait(lambda: capture(target).get_pixels() != default_pixels, "font repainted the wallpaper")

    prefs = app.prefs
    assert prefs.animation.get_active_id() == "fade"
    prefs.change("lines", 1)
    assert app.lines == ("First line",)
    prefs.animation.set_active_id("roll")
    assert app.lines == ("First line", "Second line")
    assert not prefs.line_count.get_sensitive() and prefs.line_count.get_value_as_int() == 2
    prefs.animation.set_active_id("fade")
    assert app.lines == ("First line",) and prefs.line_count.get_value_as_int() == 1
    prefs.change("lines", 2)
    prefs.change("fade_ms", 1000)
    in_motion, endpoints = set(), set()
    for animation in ANIMATIONS:
        prefs.animation.set_active_id(animation)
        assert Settings.load(settings_path()).animation == animation
        assert all(w.canvas.settings.animation == animation for w in app.windows_by_output.values())
        assert prefs.preview.old and prefs.preview.lines != prefs.preview.old
        in_motion.add((preview_frame(prefs.preview, 0.33), preview_frame(prefs.preview, 0.67)))
        endpoints.add(preview_frame(prefs.preview, 1.1))
    assert len(in_motion) == len(ANIMATIONS) and len(endpoints) == 1
    prefs.change("fade_ms", 0)
    assert prefs.preview.tick is None and not prefs.preview.old
    prefs.animation.set_active_id("fade")
    prefs.change("fade_ms", 350)

    app.prefs.monitors.set_active_id(target.key)
    app.prefs.change("lines", 1)
    app.prefs.change("color", "#d0a0ff")
    assert Settings.load(settings_path()) == app.settings
    assert app.settings.monitor == target.key
    assert len(app.windows_by_output) == 1
    yield from wait(lambda: app.lines == ("First line",), "line count applied")
    ready = time.monotonic() + 0.75
    yield from wait(lambda: time.monotonic() > ready, "finish transitions")
    yield from wait(lambda: ink(app.outputs[0]) < 10 and ink(target) > 30, "selected output only")
    subprocess.run(["swaymsg", "create_output"], check=True, stdout=subprocess.DEVNULL)
    yield from wait(lambda: len(app.outputs) == 3, "hot-plugged output enumerated")
    assert len(app.windows_by_output) == 1
    app.prefs.monitors.set_active_id("*")
    yield from wait(lambda: len(app.windows_by_output) == 3, "all three outputs enabled")
    ready = time.monotonic() + 0.75
    yield from wait(lambda: time.monotonic() > ready, "finish hotplug transition")
    yield from wait(lambda: all(ink(o) > 30 for o in app.outputs), "lyrics on hot-plugged output")
    position, started = 8.6, time.monotonic()
    bus.emit_signal(None, PATH, PLAYER, "Seeked", GLib.Variant("(x)", (8600000,)))
    yield from wait(lambda: app.lines == ("Second line",), "advance after seek", 2)
    position, started = 0, 0
    bus.emit_signal(None, PATH, PLAYER, "Seeked", GLib.Variant("(x)", (0,)))
    yield from wait(lambda: app.lines == ("First line",), "backwards seek", 2)
    status = "Paused"
    bus.emit_signal(None, PATH, PROPS, "PropertiesChanged",
                    GLib.Variant("(sa{sv}as)", (PLAYER, {"PlaybackStatus": GLib.Variant("s", status)}, [])))
    yield from wait(lambda: not app.lines and ink(target) < 10, "fade out on pause")
    metadata["xesam:title"] = GLib.Variant("s", "Encore")
    metadata["mpris:trackid"] = GLib.Variant("o", "/test/2")
    status = "Playing"
    bus.emit_signal(None, PATH, PROPS, "PropertiesChanged", GLib.Variant("(sa{sv}as)", (PLAYER, {
        "PlaybackStatus": GLib.Variant("s", status), "Metadata": GLib.Variant("a{sv}", metadata)}, [])))
    yield from wait(lambda: app.lines == ("New recording",), "resume on another track")
    assert len(queries) == 2
    print("PASS Wayland: fixed line breaks in all animations, scaling, font browser, playback sync")


def advance():
    try:
        next(scenario)
        return True
    except StopIteration:
        pass
    except Exception:
        errors.append(traceback.format_exc())
    app.quit()
    return False


bus.register_object(PATH, info.interfaces[0], None, prop, None)
owner = Gio.bus_own_name_on_connection(bus, "org.mpris.MediaPlayer2.versewalltest", Gio.BusNameOwnerFlags.NONE)
scenario = steps()
GLib.timeout_add(80, advance)
with patch("versewall.provider.urlopen", response):
    app.run(["versewall", "--background"])
if errors:
    sys.exit(errors[0])
