import time
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gtk, GtkLayerShell as Layer, Pango, PangoCairo

from .fonts import DEFAULT_FAMILIES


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


def layer_shell_available(display):
    return "Wayland" in display.__gtype__.name and Layer.is_supported()


def font_description(name):
    font_map = PangoCairo.FontMap.get_default()
    return resolve_font(name, font_map, font_map.get_serial())


@lru_cache(maxsize=64)
def resolve_font(name, font_map, _serial):
    if name:
        font = Pango.FontDescription.from_string(name)
        family = font.get_family()
        if family and font_map.get_family(family):
            return font
    fallback = next((family for family in DEFAULT_FAMILIES if font_map.get_family(family)), "Sans")
    return Pango.FontDescription.from_string(fallback)


def line_layout(cr, text, font, size, width):
    layout = PangoCairo.create_layout(cr)
    font = font.copy()
    font.set_absolute_size(round(size * Pango.SCALE))
    layout.set_font_description(font)
    layout.set_width(int(width * Pango.SCALE))
    layout.set_alignment(Pango.Alignment.CENTER)
    layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    layout.set_ellipsize(Pango.EllipsizeMode.END)
    layout.set_height(-2)
    layout.set_text(text, -1)
    return layout


def place_lines(lines, layouts, size, height, preview):
    factors = [1 if i == 0 else 0.72 for i in range(len(lines))]
    heights = [layouts[text].get_pixel_size()[1] * factor for text, factor in zip(lines, factors)]
    space = max(4, size * 0.18)
    total = sum(heights) + space * max(0, len(lines) - 1)
    top = (height - total) / 2 if preview else min(height * 0.68, height * 0.95 - total)
    y = max(0, top)
    rows = []
    for index, (text, factor, line_height) in enumerate(zip(lines, factors, heights)):
        rows.append((text, y, factor, 1 if index == 0 else 0.62))
        y += line_height + space
    return rows


def fade_weights(progress, replacing):
    if replacing:
        return max(0, 1 - 2 * progress), max(0, 2 * progress - 1)
    return 1 - progress, progress


def transition(previous, current, progress, distance, animation):
    if progress >= 1:
        return current
    if animation == "fade" or (animation == "roll" and not (previous and current)):
        # Fade through on a cue change. At the edges of a song, fade the visible side.
        outgoing, incoming = fade_weights(progress, bool(previous and current))
        return ([(text, y, factor, alpha * outgoing) for text, y, factor, alpha in previous]
                + [(text, y, factor, alpha * incoming) for text, y, factor, alpha in current])

    mix = ease(progress)
    rolls_forward = len(previous) > 1 and previous[1][0] == current[0][0]
    shared = int(rolls_forward)
    leaving = previous[:1] + previous[1 + shared:]
    rows = [(text, y - mix * distance, factor, alpha * (1 - mix))
            for text, y, factor, alpha in leaving]
    # Move each upcoming lyric to its new position without drawing it twice.
    for before, after in zip(previous[1:1 + shared], current):
        _, old_y, old_factor, old_alpha = before
        text, y, factor, alpha = after
        rows.append((text, old_y + (y - old_y) * mix,
                     old_factor + (factor - old_factor) * mix,
                     old_alpha + (alpha - old_alpha) * mix))
    rows.extend((text, y + (1 - mix) * distance, factor, alpha * mix)
                for text, y, factor, alpha in current[shared:])
    return rows


def ease(progress):
    return progress * progress * (3 - 2 * progress)


def layout_rows(rows, layouts):
    return [(layouts[text], y, factor, alpha) for text, y, factor, alpha in rows if alpha > 0]


def row_x(layout, x, factor, scale):
    left = x + (1 - factor) * layout.get_width() / (2 * Pango.SCALE)
    return round(left * scale) / scale


def row_bottom(row):
    layout, y, factor, _ = row
    return y + layout.get_pixel_size()[1] * factor


def draw_rows(cr, rows, x, color, scale, opacity=1, offset=0):
    for layout, y, factor, alpha in rows:
        alpha *= opacity
        if alpha <= 0:
            continue
        y = round((y + offset) * scale) / scale
        cr.save()
        cr.translate(row_x(layout, x, factor, scale), y)
        cr.scale(factor, factor)
        cr.move_to(0, 0)
        PangoCairo.layout_path(cr, layout)
        cr.set_source_rgba(0, 0, 0, alpha * 0.65)
        size = layout.get_font_description().get_size() / Pango.SCALE
        cr.set_line_width(max(1, size * 0.035))
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke()
        cr.set_source_rgba(color.red, color.green, color.blue, alpha)
        cr.move_to(0, 0)
        PangoCairo.show_layout(cr, layout)
        cr.restore()


def draw_wipe(cr, previous, current, progress, x, color, scale, width, height):
    bounds = []
    for layout, _, factor, _ in previous + current:
        ink = layout.get_pixel_extents()[0]
        left = row_x(layout, x, factor, scale) + ink.x * factor
        bounds.append((left, left + ink.width * factor))
    if not bounds:
        return
    left = min(left for left, _ in bounds) - 2
    right = max(right for _, right in bounds) + 2
    cut = min(width, max(0, round((left + (right - left) * progress) * scale) / scale))
    for rows, start, span in ((current, 0, cut), (previous, cut, width - cut)):
        cr.save()
        cr.rectangle(start, 0, span, height)
        cr.clip()
        draw_rows(cr, rows, x, color, scale)
        cr.restore()


def draw_zoom(cr, rows, factor, opacity, x, color, scale, width):
    if not rows or opacity <= 0:
        return
    center_y = (rows[0][1] + row_bottom(rows[-1])) / 2
    cr.save()
    cr.translate(width / 2, center_y)
    cr.scale(factor, factor)
    cr.translate(-width / 2, -center_y)
    draw_rows(cr, rows, x, color, scale, opacity)
    cr.restore()


def draw_slide(cr, previous, current, mix, x, color, scale, distance):
    if previous and current:
        gap = distance * 0.2
        distance = max(distance, row_bottom(previous[-1]) - current[0][1] + gap)
    draw_rows(cr, previous, x, color, scale, opacity=1 - mix, offset=-distance * mix)
    draw_rows(cr, current, x, color, scale, opacity=mix, offset=distance * (1 - mix))


class Canvas(Gtk.DrawingArea):
    def __init__(self, settings, preview=False):
        super().__init__()
        self.settings = settings
        self.preview = preview
        self.lines = self.old = ()
        self.started = 0
        self.tick = None
        self.layout_key = None
        self.layouts = {}
        self.connect("draw", self.paint)

    def prepare_layouts(self, cr, font, size, width, scale, progress):
        font_serial = PangoCairo.FontMap.get_default().get_serial()
        key = (font.to_string(), font_serial, size, width, scale)
        if key != self.layout_key:
            if self.layout_key is not None:
                # Settle before reflowing when the viewport or typography changes.
                self.old = ()
                self.started = 0
                progress = 1
            self.layout_key = key
            self.layouts.clear()

        # Shape each cue at its full size before it appears. Effects only transform
        # this layout, so an upcoming lyric keeps the same breaks as it takes focus.
        texts = set(self.lines)
        if progress < 1:
            texts.update(self.old)
        for text in self.layouts.keys() - texts:
            del self.layouts[text]
        for text in texts - self.layouts.keys():
            self.layouts[text] = line_layout(cr, text, font, size, width)
        return progress

    def show_lines(self, lines, *, animate=True):
        if self.lines == lines and animate:
            return
        if animate and self.settings.fade_ms:
            self.old = self.lines
            self.started = time.monotonic()
            if self.tick is None:
                self.tick = self.add_tick_callback(self.animate)
        else:
            self.old = ()
            self.started = 0
            if self.tick is not None:
                self.remove_tick_callback(self.tick)
                self.tick = None
        self.lines = lines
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

        # Transparent surfaces need grayscale coverage to avoid color fringes.
        options = cr.get_font_options()
        options.set_antialias(cairo.ANTIALIAS_GRAY)
        cr.set_font_options(options)
        font = font_description(self.settings.font)
        duration = self.settings.fade_ms / 1000
        progress = min(1, (time.monotonic() - self.started) / duration) if duration else 1
        size = self.settings.size * (0.53 if self.preview else 1)
        line_width = width * (0.91 if self.preview else 0.82)
        scale = self.get_scale_factor()
        progress = self.prepare_layouts(cr, font, size, line_width, scale, progress)
        previous = place_lines(self.old, self.layouts, size, height, self.preview) if progress < 1 else []
        current = place_lines(self.lines, self.layouts, size, height, self.preview)
        color = Gdk.RGBA()
        color.parse(self.settings.color)
        x = round((width - line_width) * scale / 2) / scale
        animation = self.settings.animation
        if progress < 1 and animation in ("wipe", "slide", "zoom"):
            old_rows = layout_rows(previous, self.layouts)
            new_rows = layout_rows(current, self.layouts)
            mix = ease(progress)
            if animation == "wipe":
                draw_wipe(cr, old_rows, new_rows, progress, x, color, scale, width, height)
            elif animation == "slide":
                draw_slide(cr, old_rows, new_rows, mix, x, color, scale, size)
            else:
                outgoing, incoming = fade_weights(mix, bool(old_rows and new_rows))
                draw_zoom(cr, old_rows, 1 + 0.14 * mix, outgoing, x, color, scale, width)
                draw_zoom(cr, new_rows, 0.84 + 0.16 * mix, incoming, x, color, scale, width)
        else:
            rows = transition(previous, current, progress, size, animation)
            draw_rows(cr, layout_rows(rows, self.layouts), x, color, scale)
        return True


class Wallpaper(Gtk.Window):
    def __init__(self, output, settings):
        super().__init__()
        self.monitor = output.monitor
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
        Layer.init_for_window(self)
        Layer.set_namespace(self, "versewall")
        Layer.set_layer(self, Layer.Layer.BOTTOM)
        Layer.set_monitor(self, output.monitor)
        for edge in (Layer.Edge.TOP, Layer.Edge.BOTTOM, Layer.Edge.LEFT, Layer.Edge.RIGHT):
            Layer.set_anchor(self, edge, True)
        Layer.set_keyboard_mode(self, Layer.KeyboardMode.NONE)
        Layer.set_exclusive_zone(self, -1)
        self.show_all()

    def on_realize(self, widget):
        window = self.get_window()
        window.input_shape_combine_region(cairo.Region(), 0, 0)
        window.set_pass_through(True)
