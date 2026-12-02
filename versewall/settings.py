from dataclasses import replace

from gi.repository import Gdk, Gtk

from .core import ANIMATIONS
from .font_browser import FontBrowser
from .render import Canvas, font_description

SAMPLE = ("The evening settles into blue", "A little light along the shore",
          "We follow where the river turns", "Past windows open to the sky",
          "Until the stars come into view", "Across the water, out of sight")


class Preferences(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Versewall")
        self.owner = app
        self.refreshing = False
        self.set_default_size(490, 570)
        self.set_position(Gtk.WindowPosition.CENTER)
        header = Gtk.HeaderBar(title="Versewall", subtitle="Wallpaper lyrics", show_close_button=True)
        self.set_titlebar(header)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.add(scroll)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin=22)
        scroll.add(box)
        self.preview = Canvas(app.settings, preview=True)
        self.preview.set_size_request(320, 150)
        box.pack_start(self.preview, False, False, 0)
        replay = Gtk.Button(label="Replay preview", halign=Gtk.Align.END)
        replay.connect("clicked", lambda _: self.update_preview(play=True))
        box.pack_start(replay, False, False, 0)
        grid = Gtk.Grid(row_spacing=12, column_spacing=24)
        box.pack_start(grid, False, False, 0)

        def row(n, caption, field):
            label = Gtk.Label(label=caption, xalign=0, hexpand=True)
            label.set_mnemonic_widget(field)
            grid.attach(label, 0, n, 1, 1)
            grid.attach(field, 1, n, 1, 1)

        self.monitors = Gtk.ComboBoxText()
        row(0, "Display", self.monitors)
        self.update_outputs()
        self.monitors.connect("changed", self.pick_monitor)
        self.color = Gtk.ColorButton(title="Lyric color")
        rgba = Gdk.RGBA()
        rgba.parse(app.settings.color)
        self.color.set_rgba(rgba)
        self.color.connect("color-set", self.pick_color)
        row(1, "Text color", self.color)

        self.font = Gtk.Button()
        self.font.connect("clicked", self.pick_font)
        self.update_font_label()
        row(2, "Font", self.font)

        def number(n, label, key, lo, hi, step):
            control = Gtk.SpinButton.new_with_range(lo, hi, step)
            control.set_value(getattr(app.settings, key))
            def on_value_changed(widget):
                if not self.refreshing:
                    self.change(key, widget.get_value_as_int())
            control.connect("value-changed", on_value_changed)
            row(n, label, control)
            return control

        self.line_count = number(3, "Visible lines", "lines", 1, 5, 1)
        number(4, "Text size (px)", "size", 14, 80, 1)
        self.animation = Gtk.ComboBoxText()
        for key, label in ANIMATIONS.items():
            self.animation.append(key, label)
        self.animation.set_active_id(app.settings.animation)
        self.animation.connect("changed", self.pick_animation)
        row(5, "Animation", self.animation)
        number(6, "Transition duration (ms)", "fade_ms", 0, 1500, 50)
        box.pack_start(Gtk.Separator(), False, False, 0)
        self.status = Gtk.Label(xalign=0, wrap=True, selectable=True)
        box.pack_start(self.status, False, False, 0)
        quit_button = Gtk.Button(label="Quit Versewall", halign=Gtk.Align.END)
        quit_button.connect("clicked", lambda _: app.quit())
        box.pack_start(quit_button, False, False, 0)
        self.update_preview()

    def update_outputs(self):
        self.refreshing = True
        self.monitors.remove_all()
        self.monitors.append("*", "All displays")
        selected = self.owner.settings.monitor
        for output in self.owner.outputs:
            self.monitors.append(output.key, output.label)
        if selected != "*" and all(o.key != selected for o in self.owner.outputs):
            self.monitors.append(selected, f"{selected} (disconnected)")
        self.monitors.set_active_id(selected)
        self.refreshing = False

    def pick_monitor(self, combo):
        if not self.refreshing and combo.get_active_id():
            self.change("monitor", combo.get_active_id())

    def pick_color(self, button):
        c = button.get_rgba()
        self.change("color", "#{:02x}{:02x}{:02x}".format(*(round(v * 255) for v in (c.red, c.green, c.blue))))

    def update_font_label(self):
        self.font.set_label(font_description(self.owner.settings.font).to_string())

    def pick_font(self, _button):
        browser = FontBrowser(self, font_description(self.owner.settings.font))
        response = browser.run()
        font = browser.get_font()
        if response == Gtk.ResponseType.OK and font:
            self.change("font", font.to_string())
        elif response == FontBrowser.DEFAULT_RESPONSE:
            self.change("font", "")
        browser.destroy()
        self.update_font_label()

    def pick_animation(self, combo):
        if combo.get_active_id():
            self.change("animation", combo.get_active_id())

    def change(self, key, value):
        self.owner.configure(replace(self.owner.settings, **{key: value}))
        self.update_preview(play=key in ("animation", "fade_ms"))

    def update_preview(self, *, play=False):
        settings = self.owner.settings
        self.refreshing = True
        self.line_count.set_value(settings.visible_lines)
        self.line_count.set_sensitive(settings.animation != "roll")
        self.refreshing = False
        self.preview.settings = settings
        self.preview.show_lines(SAMPLE[:settings.visible_lines], animate=False)
        if play:
            self.preview.show_lines(SAMPLE[1:1 + settings.visible_lines])
