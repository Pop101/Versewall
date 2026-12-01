"""LRCLIB lookups on a single worker, with bounded caching and retry delays."""

import json
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .core import Lyrics


@dataclass(frozen=True)
class Result:
    lyrics: Lyrics | None
    message: str
    ttl: int


def lookup(track, base="https://lrclib.net/api/get"):
    query = {"artist_name": track.artist, "track_name": track.title}
    if track.album:
        query["album_name"] = track.album
    if 1 <= track.duration <= 3600:
        query["duration"] = track.duration
    request = Request(base + "?" + urlencode(query), headers={
        "User-Agent": "Versewall/0.1 (https://github.com/Pop101/versewall)",
        "Accept": "application/json",
    })
    try:
        with urlopen(request, timeout=10) as response:
            data = json.loads(response.read(2_000_000))
        if not isinstance(data, dict):
            raise ValueError("expected a track record")
        if data.get("instrumental"):
            return Result(None, "Instrumental track", 3600)
        lyrics = Lyrics.parse(data.get("syncedLyrics") or "")
        if any(lyrics.lines):
            return Result(lyrics, "Synced", 86400)
        return Result(None, "No timed lyrics for this recording", 1800)
    except HTTPError as exc:
        if exc.code == 404:
            return Result(None, "No lyrics found for this recording", 1800)
        delay = exc.headers.get("Retry-After", "") if exc.headers else ""
        return Result(None, f"LRCLIB returned HTTP {exc.code} · retrying", max(30, min(86400, int(delay))) if delay.isdigit() else 60)
    except (OSError, URLError, ValueError, TypeError, AttributeError):
        return Result(None, "Couldn’t read lyrics from LRCLIB · retrying", 30)


class Fetcher:
    """Coalesce rapid track changes and keep network calls off the GTK loop."""

    def __init__(self, deliver, fetch=lookup):
        self.deliver = deliver
        self.fetch = fetch
        self.condition = threading.Condition()
        self.pending = None
        self.cache = OrderedDict()
        threading.Thread(target=self.run, daemon=True, name="lrclib").start()

    def request(self, track):
        with self.condition:
            self.pending = track
            self.condition.notify()

    def run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.pending is not None)
                track, self.pending = self.pending, None
            entry = self.cache.get(track)
            if not entry or entry[0] <= time.monotonic():
                result = self.fetch(track)
                entry = (time.monotonic() + result.ttl, result)
                self.cache[track] = entry
                if len(self.cache) > 128:
                    self.cache.popitem(last=False)
            self.cache.move_to_end(track)
            self.deliver(track, *entry)
