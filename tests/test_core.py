import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from versewall.core import Lyrics, Playback, Settings, Track
from versewall.provider import lookup


class TimingTests(unittest.TestCase):
    def test_offsets_repeated_stamps_and_blank_cues(self):
        song = Lyrics.parse("[offset:+250]\n[00:03.5][00:05.50]repeat\n[00:01.250]first\n[00:04.00]")
        self.assertEqual(song.frame(0.99, 2), ((), 1.0))
        self.assertEqual(song.frame(1, 2), (("first", "repeat"), 3.25))
        self.assertEqual(song.frame(3.5, 3), (("repeat",), 3.75))
        self.assertEqual(song.frame(4, 2), ((), 5.25))
        self.assertEqual(song.frame(9, 1), (("repeat",), None))

    def test_simultaneous_and_enhanced_lrc(self):
        song = Lyrics.parse("[00:00]hello <00:00.5>world\n[00:00]translation\n[00:01]later")
        self.assertEqual(song.frame(0, 1)[0], ("hello world · translation",))
        self.assertEqual(song.frame(1, 5)[0], ("later",))
        self.assertEqual(song.frame(0.8, 2)[0][-1], "later")

    def test_playback_clock(self):
        args = ("player", Track("Song", "Band"), "/track")
        self.assertEqual(Playback(*args, "Playing", 2, 1.5, 10).at(12), 5)
        self.assertEqual(Playback(*args, "Paused", 2, 1.5, 10).at(20), 2)
        self.assertIsNone(Playback(*args, "Playing", None, 1, 10).at(20))


class PreferencesTests(unittest.TestCase):
    def test_round_trip_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sub/settings.json"
            expected = Settings("HDMI-A-1", "#cd1234", 4, 52, 0, "Noto Serif Italic", "wipe")
            expected.save(path)
            self.assertEqual(Settings.load(path), expected)
            path.write_text('{"color": 5, "lines": true, "size": 400, "font": " "}')
            self.assertEqual(Settings.load(path), Settings())
            path.write_text('{"size": 40}')
            self.assertEqual(Settings.load(path), Settings(size=40))
            self.assertEqual(Settings.load(path).animation, "fade")
            path.write_text('{"lines": 1, "animation": "roll"}')
            self.assertEqual(Settings.load(path).visible_lines, 2)
            path.write_text('{"animation": ["wipe"]}')
            self.assertEqual(Settings.load(path), Settings())
            path.write_text("broken")
            self.assertEqual(Settings.load(path), Settings())


class ProviderTests(unittest.TestCase):
    def test_lookup_and_encoding(self):
        track = Track("Rain & Fire", "A/B", "Live", 195)
        data = json.dumps({"syncedLyrics": "[00:01.0]hello"}).encode()
        with patch("versewall.provider.urlopen", return_value=io.BytesIO(data)) as fetch:
            result = lookup(track)
        self.assertEqual(result.lyrics.lines, ("hello",))
        self.assertEqual(parse_qs(urlsplit(fetch.call_args.args[0].full_url).query), {
            "track_name": [track.title], "artist_name": [track.artist],
            "album_name": ["Live"], "duration": ["195"]})

    def test_unavailable_and_retry(self):
        track = Track("Title", "Artist")
        for data in [{"instrumental": True}, {"syncedLyrics": None}, {"syncedLyrics": "[00:00]"}]:
            with patch("versewall.provider.urlopen", return_value=io.BytesIO(json.dumps(data).encode())):
                self.assertIsNone(lookup(track).lyrics)
        for code, ttl in [(404, 1800), (429, 140)]:
            err = HTTPError("https://lrclib.net", code, "error", {"Retry-After": "140"}, None)
            with patch("versewall.provider.urlopen", side_effect=err):
                self.assertEqual(lookup(track).ttl, ttl)
