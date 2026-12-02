from gi.repository import Gtk, Pango

from .fonts import FAVORITE_GROUPS, GENERIC_FAMILIES, GROUPS, category, font_files, font_key


class FontBrowser(Gtk.Dialog):
    DEFAULT_RESPONSE = 1

    def __init__(self, parent, selected_font):
        super().__init__(title="Lyric font", transient_for=parent, modal=True, use_header_bar=True)
        self.set_default_size(590, 500)
        self.add_button("Use default", self.DEFAULT_RESPONSE)
        self.add_button("Cancel", Gtk.ResponseType.CANCEL)
        self.add_button("Apply", Gtk.ResponseType.OK)
        self.set_default_response(Gtk.ResponseType.OK)
        self.set_response_sensitive(Gtk.ResponseType.OK, False)

        content = self.get_content_area()
        content.set_spacing(12)
        content.set_border_width(16)
        self.search = Gtk.SearchEntry(placeholder_text="Search fonts")
        self.search.set_activates_default(True)
        content.pack_start(self.search, False, False, 0)
        categories = Gtk.Box()
        categories.get_style_context().add_class("linked")
        content.pack_start(categories, False, False, 0)
        self.group = "all"
        self.search_terms = ()
        self.group_buttons = {}
        leader = None
        for key, label in {"all": "All fonts", **GROUPS}.items():
            button = Gtk.RadioButton.new_with_label_from_widget(leader, label)
            button.set_mode(False)
            button.connect("toggled", self.choose_group, key)
            categories.pack_start(button, True, True, 0)
            self.group_buttons[key] = button
            leader = button

        self.fonts = Gtk.ListStore(str, str, str, str, object)
        self.filtered = self.fonts.filter_new()
        self.filtered.set_visible_func(self.matches)
        self.tree = Gtk.TreeView(model=self.filtered, headers_visible=True, enable_search=False)
        for title, index in (("Favorite", 0), ("Family", 1), ("Type", 2)):
            self.tree.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=index))
        self.tree.get_column(1).set_expand(True)
        self.tree.connect("row-activated", lambda *_: self.response(Gtk.ResponseType.OK))
        scroller = Gtk.ScrolledWindow()
        scroller.add(self.tree)
        content.pack_start(scroller, True, True, 0)

        styles = Gtk.Box(spacing=8)
        styles.pack_start(Gtk.Label(label="Style"), False, False, 0)
        self.styles = Gtk.ComboBoxText()
        styles.pack_start(self.styles, True, True, 0)
        content.pack_start(styles, False, False, 0)
        self.sample = Gtk.Label(label="The evening settles into blue", wrap=True)
        self.sample.set_size_request(-1, 52)
        content.pack_start(self.sample, False, False, 0)

        self.faces = []
        self.selected_font = selected_font
        self.tree.get_selection().connect("changed", self.choose_family)
        self.styles.connect("changed", self.update_sample)
        self.search.connect("changed", self.filter_fonts)
        self.load_fonts()
        self.show_all()
        self.search.grab_focus()

    def load_fonts(self):
        files = font_files()
        families = self.get_pango_context().list_families()
        sorted_families = sorted(families, key=lambda family: (
            font_key(family.get_name()) not in FAVORITE_GROUPS, family.get_name().casefold()))
        selected = None
        for family in sorted_families:
            name = family.get_name()
            key = font_key(name)
            if key in GENERIC_FAMILIES or not family.list_faces():
                continue
            group = category(name, files)
            row = self.fonts.append(("★" if key in FAVORITE_GROUPS else "", name, GROUPS[group], group, family))
            if key == font_key(self.selected_font.get_family() or ""):
                selected = self.fonts.get_path(row)
        if selected is not None:
            self.tree.get_selection().select_path(selected)
        else:
            self.filter_fonts()

    def matches(self, model, row, *_):
        if self.group not in ("all", model[row][3]):
            return False
        name = font_key(model[row][1])
        return all(term in name for term in self.search_terms)

    def choose_group(self, button, group):
        if button.get_active():
            self.group = group
            self.filter_fonts()

    def filter_fonts(self, *_):
        self.search_terms = tuple(font_key(word) for word in self.search.get_text().split())
        self.filtered.refilter()
        if self.tree.get_selection().get_selected()[1] is None:
            if len(self.filtered):
                self.tree.get_selection().select_path(0)
            else:
                self.sample.set_text("No matching fonts")

    def choose_family(self, selection):
        model, row = selection.get_selected()
        self.styles.remove_all()
        self.faces = []
        if row is not None:
            faces = [(face.get_face_name(), face.describe()) for face in model[row][4].list_faces()]
            faces.sort(key=lambda item: (item[1].get_style() != Pango.Style.NORMAL,
                                        abs(item[1].get_weight() - Pango.Weight.NORMAL),
                                        item[1].get_stretch() != Pango.Stretch.NORMAL, item[0].casefold()))
            for label, face in faces:
                face.unset_fields(Pango.FontMask.SIZE)
                self.faces.append(face)
                self.styles.append_text(label)
            selected = next((i for i, face in enumerate(self.faces) if face.equal(self.selected_font)), 0)
            self.styles.set_active(selected)
        self.update_sample()

    def get_font(self):
        index = self.styles.get_active()
        return self.faces[index] if 0 <= index < len(self.faces) else None

    def update_sample(self, *_):
        font = self.get_font()
        self.set_response_sensitive(Gtk.ResponseType.OK, font is not None)
        attrs = Pango.AttrList()
        if font is not None:
            font = font.copy()
            font.set_size(21 * Pango.SCALE)
            attrs.insert(Pango.attr_font_desc_new(font))
        self.sample.set_attributes(attrs)
        self.sample.set_text("The evening settles into blue" if font is not None else "No matching fonts")
