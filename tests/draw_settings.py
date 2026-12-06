# -*- coding: utf-8 -*-
"""Draw README's Settings picture, screen/<theme>_settings.jpg: a theme's
own Settings skin (vavoo_theme.config_screen(), Full HD) with the first
rows of the real Settings screen (vavoo_config.createSetup(), built with
the tests' Enigma2) and sample values.

A tool, not a test (run_tests.py does not run it); it needs Pillow:

    pip install pillow
    python3 tests/draw_settings.py [--theme halo] [--select "Choose countries"]
                                   [--normal] [--clock 20:55] [--out FILE]

Change a row's text or order in Settings and run it again, so the picture
says what the screen says."""
from __future__ import print_function
import argparse
import io
import os
import re
import sys
import xml.etree.ElementTree as ET

try:
    # (before the faked Enigma2)
    from PIL import Image, ImageDraw, ImageFont
except ImportError as e:
    print("Pillow is needed: pip install pillow (%s)" % e)
    sys.exit(2)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness                                  # noqa: E402
from harness import make, Session, V            # noqa: E402

plugin = harness.plugin
cfg = plugin.cfg
vt = harness.vt
PLUGIN_DIR = harness.PLUGIN_DIR
REPO = harness.REPO

# The values the picture shows, by setting (not by row text, which may
# change). Titles show their line, OK rows "OK"; a setting missing here
# stops the drawing with its name.
SAMPLE = {
    "text_size": "Large", "clock_format": "24 hours", "back": "Oktus",
    "show_counts": "yes", "subcategories": "yes", "fav_by_country": "yes",
    "group_sources": "yes", "logos": "no", "list_epg": "yes",
    "preview_window": "yes", "start_last": "no", "timeshift": "yes",
    "services": "4097", "catalog_source": "Auto",
    "proxy_startup_timeout": "120", "playlist_key": "",
    "epg_enabled": "no", "autobouquetupdate": "no",
    "list_position": "Bottom", "stmain": "yes", "stats_enabled": "yes",
    "debug_logging": "no",
}


class ConfigList(object):
    """The Settings list as Enigma2's ConfigList keeps it."""

    def __init__(self, entries):
        self.list = entries
        self.l = self
        self.index = 0

    def setList(self, entries):
        self.list = entries

    def getCurrent(self):
        return self.list[self.index] if self.list else None

    def getCurrentIndex(self):
        return self.index

    def setCurrentIndex(self, i):
        self.index = i


def settings_rows(theme):
    """[(name, value, description)] of the real Settings screen."""
    plugin.ConfigListScreen.__init__ = \
        lambda self, entries, session=None, on_change=None: \
        self.__setitem__("config", ConfigList(entries))
    plugin.getConfigListEntry = lambda *a: a
    cfg.theme = V(theme)
    plugin.current_theme = lambda: theme
    screen = make(plugin.vavoo_config, Session())
    keys = dict((id(getattr(cfg, k)), k) for k in dir(cfg)
                if not k.startswith("_"))
    # the rows that do something on OK (they show "OK"), as declared
    with io.open(os.path.join(PLUGIN_DIR, "ui_base.py"),
                 encoding="utf-8") as f:
        actions = set(re.findall(
            r"^cfg\.(\w+) = NoSave\(ConfigAction\(\)\)", f.read(), re.M))
    out = []
    for entry in screen["config"].list:
        element = entry[1]
        key = keys.get(id(element), "?")
        if element is cfg.section:
            value = u"——"
        elif key in actions:
            value = u"OK"
        elif key == "theme":
            value = theme.capitalize()
        elif key in SAMPLE:
            value = SAMPLE[key]
        else:
            raise SystemExit("No sample value for the setting %r (row %r): "
                             "add it to SAMPLE" % (key, entry[0]))
        out.append((plugin.to_text(entry[0]), plugin.to_text(value),
                    plugin.to_text(entry[2]) if len(entry) > 2 else u""))
    return out


def colour(text):
    text = text.lstrip("#")[-6:]
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def box(el):
    x, y = [int(v) for v in el.get("position").split(",")]
    w, h = [int(v) for v in el.get("size").split(",")]
    return x, y, w, h


class Picture(object):
    def __init__(self, skin):
        self.root = ET.fromstring(skin)
        self.fonts = dict((name, path)
                          for path, name in vt.fonts_to_register(PLUGIN_DIR))
        self.image = Image.new("RGBA", (1920, 1080),
                               colour(self.root.get("backgroundColor")))
        self.widgets = {}
        for el in self.root:
            self.widgets[el.get("name") or el.get("source")] = el

    def font(self, spec):
        name, size = spec.split(";")
        return ImageFont.truetype(self.fonts[name], int(size))

    def paste(self, path, x, y, w, h):
        pic = Image.open(path).convert("RGBA")
        if pic.size != (w, h):
            pic = pic.resize((w, h), Image.LANCZOS)
        self.image.alpha_composite(pic, (x, y))

    def pictures(self):
        for el in sorted(self.root, key=lambda e: int(e.get("zPosition", 0))):
            if el.tag == "ePixmap":
                self.paste(el.get("pixmap"), *box(el))

    def wrap(self, draw, text, font, width):
        lines, line = [], u""
        for word in text.split():
            trial = (line + u" " + word).strip()
            if not line or draw.textlength(trial, font=font) <= width - 20:
                line = trial
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
        return lines

    def label(self, name, text):
        el = self.widgets[name]
        x, y, w, h = box(el)
        draw = ImageDraw.Draw(self.image)
        font = self.font(el.get("font"))
        lines = [text] if el.get("noWrap") == "1" else \
            self.wrap(draw, text, font, w)
        step = int(font.size * 1.25)
        top = y + (h - step * len(lines)) // 2 + step // 2
        align = el.get("halign", "left")
        for i, line in enumerate(lines):
            at = {"center": (x + w // 2, "mm"),
                  "right": (x + w, "rm")}.get(align, (x, "lm"))
            draw.text((at[0], top + i * step), line, font=font,
                      fill=colour(el.get("foregroundColor", "#ffffff")),
                      anchor=at[1])

    def config_list(self, rows, selected):
        el = self.widgets["config"]
        x, y, w, h = box(el)
        row_h = int(el.get("itemHeight"))
        rows = rows[:h // row_h]
        self.paste(el.get("selectionPixmap"), x, y + selected * row_h, w,
                   row_h)
        draw = ImageDraw.Draw(self.image)
        font = self.font(el.get("font"))
        fill = colour(el.get("foregroundColor", "#ffffff"))
        for i, (name, value, _info) in enumerate(rows):
            middle = y + i * row_h + row_h // 2
            draw.text((x + 15, middle), name, font=font, fill=fill,
                      anchor="lm")
            draw.text((x + w - 15, middle), value, font=font, fill=fill,
                      anchor="rm")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--theme", default="halo",
                        choices=list(vt.MODERN_THEMES))
    parser.add_argument("--select", default="Choose countries")
    parser.add_argument("--normal", action="store_true",
                        help="normal text (default: large)")
    parser.add_argument("--clock", default="20:55")
    parser.add_argument("--out")
    args = parser.parse_args()
    out = args.out or os.path.join(REPO, "screen",
                                   "%s_settings.jpg" % args.theme)

    rows = settings_rows(args.theme)
    names = [name for name, _v, _i in rows]
    if args.select not in names:
        raise SystemExit("No row %r: %s" % (args.select, names))
    selected = names.index(args.select)
    skin = plugin.to_text(vt.config_screen(
        args.theme, not args.normal, 1920, base_dir=PLUGIN_DIR))
    picture = Picture(skin)
    picture.pictures()
    picture.config_list(rows, selected)
    picture.label("description", rows[selected][2])
    picture.label("version", u"V." + plugin.to_text(plugin.__version__))
    picture.label("global.CurrentTime", plugin.to_text(args.clock))
    picture.label("red", u"Back")
    picture.label("green", u"- - - -")
    picture.image.convert("RGB").save(out, "JPEG", quality=90,
                                      optimize=True)
    print("Drawn: %s (%d bytes)" % (out, os.path.getsize(out)))


if __name__ == "__main__":
    try:
        main()
        code = 0
    except SystemExit as e:
        print(e)
        code = e.code if isinstance(e.code, int) else 1
    harness.e2env.exit_now(code)
