import time
from collections import Counter
from dataclasses import dataclass

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, Gtk, Pango, PangoCairo

try:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell as Layer
except (ImportError, ValueError):
    Layer = None


@dataclass
class Output:
    key: str
    label: str
    monitor: object
    geometry: object


def outputs(display):
    result = []
    counts = Counter()
    screen = display.get_default_screen()
    for i in range(display.get_n_monitors()):
        monitor = display.get_monitor(i)
        rect = monitor.get_geometry()
        model = monitor.get_model() or "Display"
        plug = screen.get_monitor_plug_name(i)
        base = plug or " ".join(filter(None, [monitor.get_manufacturer(), model]))
        counts[base] += 1
        key = base if counts[base] == 1 else f"{base} ({counts[base]})"
        label = f"{key}  ·  {rect.width} × {rect.height}"
        result.append(Output(key, label, monitor, rect))
    return result


def backend(display):
    kind = display.__gtype__.name.lower()
    if "wayland" in kind:
        if Layer and Layer.is_supported():
            return "wayland"
        return "shell"
    if "x11" in kind and display.get_default_screen().is_composited():
        return "x11"
    return "unavailable"


def draw_lines(cr, width, height, lines, settings, opacity, preview):
    if not lines or opacity <= 0:
        return
    color = Gdk.RGBA()
    color.parse(settings.color)
    # GTK uses logical pixels and scales the backing surface for HiDPI outputs.
    size = (settings.size * 0.53) if preview else settings.size
    max_width = width * (0.91 if preview else 0.82)
    blocks = []
    for index, line in enumerate(lines):
        layout = PangoCairo.create_layout(cr)
        font = Pango.FontDescription()
        font.set_family("Sans")
        font.set_weight(Pango.Weight.SEMIBOLD if index == 0 else Pango.Weight.NORMAL)
        font.set_absolute_size(round(size * (1 if index == 0 else 0.72) * Pango.SCALE))
        layout.set_font_description(font)
        layout.set_width(int(max_width * Pango.SCALE))
        layout.set_alignment(Pango.Alignment.CENTER)
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        layout.set_height(-2)
        layout.set_text(line, -1)
        blocks.append((layout, layout.get_pixel_size()[1]))
    space = max(4, size * 0.18)
    total = sum(h for _, h in blocks) + space * (len(blocks) - 1)
    top = (height - total) / 2 if preview else min(height * 0.68, height * 0.95 - total)
    x, y = (width - max_width) / 2, max(0, top)
    for index, (layout, h) in enumerate(blocks):
        alpha = opacity * (1 if index == 0 else 0.62)
        cr.move_to(x + 1, y + 2)
        PangoCairo.layout_path(cr, layout)
        cr.set_source_rgba(0, 0, 0, alpha * 0.68)
        cr.set_line_width(max(1.5, size * 0.065))
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke_preserve()
        cr.fill()
        cr.set_source_rgba(color.red, color.green, color.blue, alpha)
        cr.move_to(x, y)
        PangoCairo.show_layout(cr, layout)
        y += h + space


class Canvas(Gtk.DrawingArea):
    def __init__(self, settings, preview=False):
        super().__init__()
        self.settings = settings
        self.preview = preview
        self.lines = self.old = ()
        self.started = 0
        self.tick = None
        self.connect("draw", self.paint)

    def show_lines(self, lines):
        if self.lines == lines:
            return
        self.old, self.lines = self.lines, lines
        self.started = time.monotonic()
        if self.tick is None:
            self.tick = self.add_tick_callback(self.animate)
        self.queue_draw()

    def animate(self, widget, clock):
        self.queue_draw()
        if (time.monotonic() - self.started) * 1000 >= self.settings.fade_ms:
            self.old = ()
            self.tick = None
            return False
        return True

    def paint(self, widget, cr):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        cr.save()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        if self.preview:
            cr.set_source_rgb(0.12, 0.16, 0.20)
        else:
            cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.restore()
        duration = self.settings.fade_ms / 1000
        progress = min(1, (time.monotonic() - self.started) / duration) if duration else 1
        if self.old and self.lines:
            outgoing, incoming = max(0, 1 - 2 * progress), max(0, 2 * progress - 1)
        else:
            outgoing, incoming = 1 - progress, progress
        draw_lines(cr, width, height, self.old, self.settings, outgoing, self.preview)
        draw_lines(cr, width, height, self.lines, self.settings, incoming, self.preview)
        return True


class Wallpaper(Gtk.Window):
    def __init__(self, output, mode, settings):
        super().__init__()
        self.set_title("Versewall lyrics")
        self.set_decorated(False)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        self.canvas = Canvas(settings)
        self.add(self.canvas)
        self.connect("realize", self.on_realize)
        if mode == "wayland":
            Layer.init_for_window(self)
            Layer.set_namespace(self, "versewall")
            Layer.set_layer(self, Layer.Layer.BOTTOM)
            Layer.set_monitor(self, output.monitor)
            for edge in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
                Layer.set_anchor(self, edge, True)
            Layer.set_keyboard_mode(self, Layer.KeyboardMode.NONE)
            Layer.set_exclusive_zone(self, -1)
        else:
            self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
            self.set_skip_taskbar_hint(True)
            self.set_skip_pager_hint(True)
            self.set_keep_below(True)
            self.stick()
            rect = output.geometry
            self.set_default_size(rect.width, rect.height)
            self.move(rect.x, rect.y)
        self.show_all()

    def on_realize(self, widget):
        window = self.get_window()
        window.input_shape_combine_region(cairo.Region(), 0, 0)
        window.set_pass_through(True)
