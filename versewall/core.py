"""Playback, LRC timing and settings independent of the desktop toolkit."""

import bisect
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_FONT = "Inter Medium"
ANIMATIONS = {"fade": "Fade", "roll": "Roll", "wipe": "Wipe", "slide": "Slide", "zoom": "Zoom"}
DEFAULT_ANIMATION = "fade"


@dataclass(frozen=True)
class Track:
    title: str
    artist: str
    album: str = ""
    duration: int = 0  # seconds


@dataclass(frozen=True)
class Playback:
    player: str
    track: Track
    track_id: str
    status: str
    position: float | None
    rate: float
    measured: float

    def at(self, now):
        if self.position is None:
            return None
        elapsed = (now - self.measured) * self.rate if self.status == "Playing" else 0
        return max(0.0, self.position + elapsed)


STAMP = re.compile(r"\[(\d+):([0-5]\d)(?:[.:](\d{1,3}))?\]")
OFFSET = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.I)
WORD_STAMP = re.compile(r"<\d+:\d{2}(?:[.:]\d{1,3})?>")


@dataclass(frozen=True)
class Lyrics:
    times: tuple
    lines: tuple

    @classmethod
    def parse(cls, text):
        offset = OFFSET.search(text)
        shift = int(offset[1]) / 1000 if offset else 0
        cues = {}
        for row in text.splitlines():
            row = row.lstrip("\ufeff ").strip()
            stamps = []
            while match := STAMP.match(row):
                seconds = 60 * int(match[1]) + int(match[2])
                fraction = int((match[3] or "0").ljust(3, "0")) / 1000
                stamps.append(max(0, seconds + fraction - shift))
                row = row[match.end():].lstrip()
            line = WORD_STAMP.sub("", row).strip()
            for stamp in stamps:
                # Merge simultaneous voices or translations. Empty cues mark breaks.
                group = cues.setdefault(stamp, [])
                if line and line not in group:
                    group.append(line)
        times = tuple(sorted(cues))
        return cls(times, tuple(" · ".join(cues[t]) for t in times))

    def frame(self, position, count):
        """Return visible lines and the next time the displayed block changes."""
        index = bisect.bisect_right(self.times, position) - 1
        upcoming = index + 1
        deadline = self.times[upcoming] if upcoming < len(self.times) else None
        if index < 0 or not self.lines[index]:
            return (), deadline
        visible = []
        for line in self.lines[index:index + count]:
            if not line:
                break
            visible.append(line)
        return tuple(visible), deadline


@dataclass(frozen=True)
class Settings:
    monitor: str = "*"
    color: str = "#ffffff"
    lines: int = 2
    size: int = 36
    fade_ms: int = 350
    font: str = DEFAULT_FONT
    animation: str = DEFAULT_ANIMATION

    @property
    def visible_lines(self):
        return 2 if self.animation == "roll" else self.lines

    @classmethod
    def load(cls, path):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        defaults = cls()
        def integer(key, lo, hi):
            value = raw.get(key)
            return value if type(value) is int and lo <= value <= hi else getattr(defaults, key)
        color = raw.get("color")
        monitor = raw.get("monitor")
        font = raw.get("font")
        if not isinstance(font, str) or not font.strip() or not font.isprintable():
            font = defaults.font
        animation = raw.get("animation")
        if not isinstance(animation, str) or animation not in ANIMATIONS:
            animation = defaults.animation
        return cls(monitor if isinstance(monitor, str) and monitor else "*",
                   color if isinstance(color, str) and re.fullmatch("#[0-9a-fA-F]{6}", color) else defaults.color,
                   integer("lines", 1, 5), integer("size", 14, 80), integer("fade_ms", 0, 1500),
                   font.strip(), animation)

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as out:
            tmp = Path(out.name)
        try:
            tmp.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def settings_path():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "versewall/settings.json"
