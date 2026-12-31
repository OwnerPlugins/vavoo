# -*- coding: utf-8 -*-
"""Classic's background: the choice (Settings -> Background, Oktus /
Kiddac) shows on every screen that has one, opaque and of exactly the
size the skin declares.

1.98 pointed the list, Settings and pick skins at fixed opaque pictures
(the OpenPLi flicker: an alpha channel, pictures 2 px taller than the
widget), and apply_selected_background() only replaced default.png: the
choice was gone from them, and Full HD showed Kiddac to everyone. Now
each choice has <name>_<W>x<H>.jpg per declared size
(tests/make_backgrounds.py) and apply_selected_background() puts the
chosen one in by the widget's size."""
from __future__ import print_function
import io
import os
import re
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness                                  # noqa: E402
from harness import check, finish, V            # noqa: E402

plugin = harness.plugin
SKIN = os.path.join(harness.PLUGIN_DIR, "skin")
FOLDER = {"hd": "images", "fhd": "images_new", "wqhd": "images_new"}
PIXMAP_RE = re.compile(r'<ePixmap\b[^>]*>')
ATTR_RE = re.compile(r'\b(pixmap|size)="([^"]*)"')


def picture_info(path):
    """(width, height, opaque) from a PNG's or a JPEG's header."""
    with io.open(path, "rb") as f:
        data = f.read()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        width, height = struct.unpack(">II", data[16:24])
        colour_type = bytearray(data[25:26])[0]
        return width, height, colour_type in (0, 2)  # grey / RGB, no alpha
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            marker = bytearray(data[i + 1:i + 2])[0]
            length = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xc0 <= marker <= 0xcf and marker not in (0xc4, 0xc8, 0xcc):
                height, width = struct.unpack(">HH", data[i + 5:i + 9])
                return width, height, True
            i += 2 + length
    return None


def backgrounds(text):
    """[(pixmap, width, height)] of a skin's background <ePixmap>s."""
    if not isinstance(text, type(u"")):
        text = text.decode("utf-8")
    found = []
    for element in PIXMAP_RE.findall(text):
        attrs = dict(ATTR_RE.findall(element))
        pixmap = attrs.get("pixmap", "")
        if os.path.basename(
                os.path.dirname(pixmap)) in (
                "images",
                "images_new"):
            width, height = [int(n) for n in attrs["size"].split(",")]
            found.append((pixmap, width, height))
    return found


def skin_files(res):
    return sorted(name for name in os.listdir(os.path.join(SKIN, res))
                  if name.endswith(".xml"))


real = (plugin.BackPath, plugin.skin_path, plugin.cfg.back)

print("== the choices")
names = sorted(value for value, _label in plugin.BakP)
check(
    names == [
        "kiddac",
        "oktus"],
    "Oktus and Kiddac, nothing else: %r" %
    names)
for folder in ("images", "images_new"):
    pngs = sorted(n for n in os.listdir(os.path.join(SKIN, folder))
                  if n.endswith(".png"))
    check(
        pngs == [
            "kiddac.png",
            "oktus.png"],
        "%s: only the choices are .png (BakP lists them): %r" %
        (folder,
         pngs))

print("== the skins as they are (Oktus, the default)")
screens = 0
for res in ("hd", "fhd", "wqhd"):
    for name in skin_files(res):
        with io.open(os.path.join(SKIN, res, name), "rb") as f:
            raw = f.read()
        for pixmap, width, height in backgrounds(raw):
            screens += 1
            file_name = os.path.basename(pixmap)
            path = os.path.join(SKIN, FOLDER[res], file_name)
            check(file_name == "oktus_%dx%d.jpg" % (width, height),
                  "%s/%s: %s" % (res, name, file_name))
            check(os.path.dirname(pixmap).endswith("/skin/" + FOLDER[res]),
                  "%s/%s: in %s" % (res, name, FOLDER[res]))
            info = os.path.isfile(path) and picture_info(path)
            check(
                info == (
                    width, height, True), "%s/%s: there, %dx%d, opaque: %r" %
                (res, name, width, height, info))
check(screens == 18, "18 skins with a background (list, Settings, pick, "
      "their DreamOS twins, three resolutions): %d" % screens)

print("== each choice on each screen")
for res in ("hd", "fhd", "wqhd"):
    plugin.BackPath = os.path.join(SKIN, FOLDER[res])
    plugin.skin_path = os.path.join(SKIN, res)
    for name in skin_files(res):
        raw = plugin.read_classic_skin(name, background=False)
        if not backgrounds(raw):
            plugin.cfg.back = V("kiddac")
            check(plugin.read_classic_skin(name) == raw,
                  "%s/%s: no background, left as it is" % (res, name))
            continue
        seen = {}
        for back in names:
            plugin.cfg.back = V(back)
            text = plugin.read_classic_skin(name)
            check(type(text) is type(raw), "%s/%s: the same type (Python 2: "
                  "bytes, for Enigma2's parser)" % (res, name))
            for pixmap, width, height in backgrounds(text):
                wanted = os.path.join(plugin.BackPath,
                                      "%s_%dx%d.jpg" % (back, width, height))
                info = os.path.isfile(pixmap) and picture_info(pixmap)
                check(pixmap == wanted and info == (width, height, True),
                      "%s/%s %s: its own %dx%d, opaque: %s %r" % (
                          res, name, back, width, height, pixmap, info))
                seen[back] = pixmap
            raw_rest = PIXMAP_RE.sub(
                "", raw if isinstance(
                    raw, str) else raw.decode("utf-8"))
            text_rest = PIXMAP_RE.sub(
                "", text if isinstance(
                    text, str) else text.decode("utf-8"))
            check(
                raw_rest == text_rest, "%s/%s %s: nothing else changed" %
                (res, name, back))
        check(len(set(seen.values())) == len(names),
              "%s/%s: a file per choice (Enigma2 caches pictures by path)" % (res, name))

print("== a picture of the user's own, and a choice with no file")
own = tempfile.mkdtemp(prefix="vavoo_back_")
with io.open(os.path.join(own, "mine.png"), "wb") as f:
    f.write(b"\x89PNG\r\n\x1a\n")
plugin.BackPath = own
plugin.skin_path = os.path.join(SKIN, "fhd")
plugin.cfg.back = V("mine")
text = plugin.read_classic_skin("defaultListScreen.xml")
if not isinstance(text, type(u"")):
    text = text.decode("utf-8")
got = [dict(ATTR_RE.findall(e)).get("pixmap") for e in PIXMAP_RE.findall(text)]
check(got == [os.path.join(own, "mine.png")], "its .png: %r" % got)
plugin.cfg.back = V("gone")
raw = plugin.read_classic_skin("defaultListScreen.xml", background=False)
check(plugin.read_classic_skin("defaultListScreen.xml") == raw,
      "no file for the choice: the skin as it is (its Oktus)")
check(
    plugin.background_file(
        "gone",
        1920,
        1080) is None,
    "background_file(): None")


class Broken(object):
    @property
    def value(self):
        raise ValueError("no setting")


plugin.cfg.back = Broken()
check(plugin.apply_selected_background(raw) == raw,
      "a setting that cannot be read: the skin as it is, no error")

plugin.BackPath, plugin.skin_path, plugin.cfg.back = real
finish()
