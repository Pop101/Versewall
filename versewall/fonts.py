"""Favorite families and classification of fonts visible to Pango."""

import struct
import subprocess
import unicodedata
from functools import lru_cache

from fontTools.ttLib import TTFont, TTLibError

GROUPS = {"serif": "Serif", "sans": "Sans serif", "script": "Script"}

FAVORITES = {
    "sans": (
        "Bahnschrift", "Agency FB", "Berlin Sans", "Berlin Sans FB", "Berlin Sans FB Demi",
        "Cascadia Mono", "Century Gothic", "Eras ITC", "Eras Bold ITC", "Eras Demi ITC",
        "Eras Light ITC", "Eras Medium ITC", "Lucida Console", "Montserrat",
        "Ostrich Sans", "Ostrich Sans Rounded", "Urbanist", "Outfit",
    ),
    "serif": (
        "Footlight MT", "Footlight MT Light", "Lucida Bright", "Modern No. 20",
        "OPTIwtcGoudy", "WTC Goudy", "WTC Goudy Old Style", "Goudy Old Style",
        "Poor Richard", "Rockwell", "Rockwell Extra Bold", "SimSun", "NSimSun",
        "Libre Baskerville", "Baskerville", "Baskerville Old Face", "GFS Baskerville",
        "Fraunces", "Bitter",
    ),
    "script": (
        "Harlow Solid", "Harlow Solid Italic", "Kunstler Script", "Lucida Calligraphy",
        "Lucida Calligraphy Italic", "Monotype Corsiva", "Monotype Cursiva", "Parchment",
        "Vivaldi", "Lobster",
    ),
}
DEFAULT_FAMILIES = ("Bahnschrift", "Outfit", "Urbanist", "Montserrat")


def font_key(text):
    return "".join(char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum())


FAVORITE_GROUPS = {font_key(name): group for group, names in FAVORITES.items() for name in names}
GENERIC_FAMILIES = {"sans", "sansserif", "serif", "monospace", "systemui", "cursive", "fantasy", "emoji"}


@lru_cache(maxsize=1024)
def table_category(path, index):
    try:
        with TTFont(path, fontNumber=index, lazy=True) as font:
            table = font.get("OS/2")
            if table is None:
                return None
            family_class = table.sFamilyClass >> 8
            panose = table.panose
    except (OSError, TTLibError, ValueError, IndexError, AttributeError, struct.error):
        return None

    # OpenType stores the IBM family class and PANOSE letterform metadata here.
    if family_class == 10 or panose.bFamilyType == 3:
        return "script"
    if family_class in (1, 2, 3, 4, 5, 7):
        return "serif"
    if family_class == 8:
        return "sans"
    if panose.bFamilyType == 2:
        if 2 <= panose.bSerifStyle <= 10:
            return "serif"
        if 11 <= panose.bSerifStyle <= 15:
            return "sans"
    return None


def font_files():
    try:
        result = subprocess.run(["fc-list", "--format", "%{family}\t%{file}\t%{index}\n"],
                                check=True, capture_output=True, encoding="utf-8", errors="replace", timeout=3)
    except (OSError, subprocess.SubprocessError):
        return {}
    files = {}
    for line in result.stdout.splitlines():
        families, path, index = line.split("\t") if line.count("\t") == 2 else ("", "", "")
        if path and index.isdecimal():
            for name in families.split(","):
                files.setdefault(font_key(name), set()).add((path, int(index) & 0xffff))
    return files


def category(name, files):
    key = font_key(name)
    if key in FAVORITE_GROUPS:
        return FAVORITE_GROUPS[key]
    if any(hint in key for hint in ("script", "calligraph", "chancery", "handwrit", "cursive", "brush", "blackletter")):
        return "script"
    if "sans" in key:
        return "sans"
    if any(hint in key for hint in ("serif", "mincho", "song", "ming")):
        return "serif"
    for path, index in sorted(files.get(key, ())):
        group = table_category(path, index)
        if group:
            return group
    return "sans"
