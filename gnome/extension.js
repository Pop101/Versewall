import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const APP = 'io.github.Pop101.Versewall';
const IFACE = APP + '.Renderer';
const PATH = '/io/github/Pop101/Versewall/Renderer';

export default class Versewall extends Extension {
    enable() {
        this._root = new Clutter.Actor({reactive: false});
        Main.layoutManager._backgroundGroup.add_child(this._root);
        this._generation = 0;
        this._monitorId = Main.layoutManager.connect('monitors-changed', () => this._paint());
        this._watch = Gio.bus_watch_name(Gio.BusType.SESSION, APP, Gio.BusNameWatcherFlags.NONE,
            (bus, _name, owner) => this._attach(bus, owner), () => this._detach());
    }

    _attach(bus, owner) {
        this._detach();
        const generation = ++this._generation;
        let received = false;
        this._subscription = bus.signal_subscribe(owner, IFACE, 'Changed', PATH, null,
            Gio.DBusSignalFlags.NONE, (_b, _sender, _path, _iface, _signal, args) => {
                if (this._generation !== generation)
                    return;
                received = true;
                this._state = JSON.parse(args.deepUnpack()[0]);
                this._paint();
            });
        bus.call(owner, PATH, IFACE, 'Snapshot', null, new GLib.VariantType('(s)'),
            Gio.DBusCallFlags.NONE, 3000, null, (connection, result) => {
                try {
                    const [json] = connection.call_finish(result).deepUnpack();
                    if (this._generation === generation && !received) {
                        this._state = JSON.parse(json);
                        this._paint();
                    }
                } catch (error) {
                    if (this._generation === generation)
                        console.warn('Versewall snapshot:', error.message);
                }
            });
    }

    _detach() {
        this._generation++;
        if (this._subscription)
            Gio.DBus.session.signal_unsubscribe(this._subscription);
        this._subscription = 0;
        this._state = null;
        this._root?.destroy_all_children();
    }

    _paint() {
        const state = this._state;
        if (!state?.outputs || !this._root)
            return;
        for (const old of this._root.get_children()) {
            old.remove_all_transitions();
            old.ease({opacity: 0, duration: state.fade / 2, onComplete: () => old.destroy()});
        }
        if (!state.lines?.length)
            return;
        for (const m of Main.layoutManager.monitors) {
            if (!state.outputs.some(([x, y]) => x === m.x && y === m.y))
                continue;
            const width = Math.round(m.width * 0.82);
            const box = new St.BoxLayout({reactive: false, opacity: 0,
                width, style: `spacing: ${Math.round(state.size * 0.18)}px;`});
            box.layout_manager.orientation = Clutter.Orientation.VERTICAL;
            this._root.add_child(box);
            state.lines.forEach((text, i) => {
                const size = Math.round(state.size * (i === 0 ? 1 : 0.72));
                const label = new St.Label({text, reactive: false, opacity: i === 0 ? 255 : 160,
                    style: `color: ${state.color}; font-size: ${size}px; font-weight: ${i === 0 ? 600 : 400}; text-shadow: 1px 2px 3px black;`});
                label.clutter_text.line_alignment = Pango.Alignment.CENTER;
                label.clutter_text.line_wrap = true;
                label.clutter_text.line_wrap_mode = Pango.WrapMode.WORD_CHAR;
                box.add_child(label);
            });
            const [, height] = box.get_preferred_height(width);
            box.set_position(m.x + (m.width - width) / 2,
                m.y + Math.max(0, Math.min(m.height * 0.68, m.height * 0.95 - height)));
            box.ease({opacity: 255, duration: state.fade / 2, delay: state.fade / 2});
        }
    }

    disable() {
        Gio.bus_unwatch_name(this._watch);
        Main.layoutManager.disconnect(this._monitorId);
        this._detach();
        this._root.destroy();
        this._root = null;
    }
}
