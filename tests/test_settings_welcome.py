# -*- coding: utf-8 -*-
"""Settings by section, as in the app (every row, a title over each
group, UP / DOWN over the titles, CH+ / CH- from section to section,
Reload List and Check for update), a change in a row that goes away
kept, and the welcome of a new install (the look, the countries, a
PIN) - never on an install in use."""
from __future__ import print_function
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness                                  # noqa: E402
from harness import check, finish, make, Session, MENUS, MENU_CANCELS  # noqa: E402
plugin = harness.plugin
store = harness.store
cfg = plugin.cfg


class El(object):
    """A setting: value, saved value, save / cancel / isChanged."""

    def __init__(self, value):
        self.value = self.saved = value

    def isChanged(self):
        return self.value != self.saved

    def getValue(self):
        return self.value

    def save(self):
        self.saved = self.value

    def cancel(self):
        self.value = self.saved


class FakeConfigList(object):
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

    def isChanged(self):
        return False


plugin.ConfigListScreen.__init__ = lambda self, entries, session=None, on_change=None: \
    self.__setitem__("config", FakeConfigList(entries))
plugin.getConfigListEntry = lambda *a: a
plugin.cfg.theme = harness.V("prism")
cfg.show_counts = El(True)

print("== Settings: every row, by section (the app's)")
scr = make(plugin.vavoo_config, Session())
rows = scr["config"].list
labels = [plugin.to_text(r[0]) for r in rows]
titles = [plugin.to_text(r[0]) for r in rows if r[1] is cfg.section]
check(titles == [u"\u2014\u2014  " + t for t in (
    "GENERAL", "CHANNEL LISTS", "PLAYER", "PARENTAL CONTROL & RECORDINGS",
    "CONNECTION", "BOUQUETS & EPG", "BACKUP & HELP")],
    "the sections in the app's order: %r" % titles)
check(rows[0][1] is cfg.section and labels[1] == "Theme",
      "a title first, Theme under it")
check(scr["config"].index == 1, "opens on Theme, not on the title")
check(not any(r[1] is getattr(cfg, "more_settings", None) for r in rows)
      and not hasattr(plugin, "basic_rows"),
      "no 'All settings' row any more: every row is there")


def section_of(label):
    here = None
    for r in rows:
        if r[1] is cfg.section:
            here = plugin.to_text(r[0]).split(u"  ", 1)[1]
        elif plugin.to_text(r[0]) == label:
            return here
    return None


for label, section in (
        ("Theme", "GENERAL"), ("Clock Format", "GENERAL"),
        ("Choose countries", "CHANNEL LISTS"),
        ("Show Counts", "CHANNEL LISTS"),
        ("View Favourites (Ok to open)", "CHANNEL LISTS"),
        ("Pause Live TV", "PLAYER"),
        ("Movie Services Reference", "PLAYER"),
        ("Parental Control", "PARENTAL CONTROL & RECORDINGS"),
        ("Recordings", "PARENTAL CONTROL & RECORDINGS"),
        ("Catalog/Stream Source", "CONNECTION"),
        ("Reload List", "CONNECTION"),
        ("Remote in the browser", "CONNECTION"),
        ("Favourites from the phone", "BACKUP & HELP"),
        ("Enable Vavoo EPG", "BOUQUETS & EPG"),
        ("Link in Main Menu", "BOUQUETS & EPG"),
        ("Backup Settings & Favourites", "BACKUP & HELP"),
        ("Check for update", "BACKUP & HELP"),
        ("Debug logging", "BACKUP & HELP"),
        ("About", "BACKUP & HELP")):
    check(section_of(label) == section,
          "%s under %s (%s)" % (label, section, section_of(label)))
elements = set(id(r[1]) for r in rows)
for name in ("theme", "text_size", "clock_format", "show_counts",
             "genm3u", "playlist_key", "catalog_source",
             "proxy_startup_timeout", "epg_enabled", "preview_window",
             "start_last", "timeshift", "list_epg", "group_sources",
             "fav_by_country", "logos", "subcategories",
             "autobouquetupdate", "services", "list_position", "stmain",
             "stats_enabled", "debug_logging", "choose_countries",
             "parental", "recordings", "record_folder", "backup",
             "restore", "show_log", "view_favourites", "clear_favourites",
             "licences", "about", "reload_list", "check_update",
             "phone_favourites", "web_remote"):
    check(id(getattr(cfg, name)) in elements, "%s has its row" % name)
check(id(cfg.web_remote_qr) not in elements,
      "the remote off: no row for its QR code")
real_remote = cfg.web_remote
cfg.web_remote = El(True)
scr.createSetup()
items = [r[1] for r in scr["config"].list]
check(items.index(cfg.web_remote_qr) == items.index(cfg.web_remote) + 1,
      "the remote on: its QR code's row under it")
cfg.web_remote = real_remote
scr.createSetup()

print("== UP / DOWN step over the titles, CH+ / CH- jump")
general = [i for i, r in enumerate(rows) if r[1] is cfg.section]
scr["config"].index = general[1] - 1            # the last row of General
scr.keyDown()
check(scr["config"].index == general[1] + 1,
      "DOWN from General's last row: the first of Channel lists")
scr.keyUp()
check(scr["config"].index == general[1] - 1, "UP: back over the title")
scr["config"].index = 1
scr.keyUp()
check(scr["config"].index == len(rows) - 1, "UP on the first row: the last")
scr.keyDown()
check(scr["config"].index == 1, "DOWN on the last row: the first")
scr.next_section()
check(scr["config"].index == general[1] + 1, "CH+: Channel lists' first row")
scr.next_section()
check(scr["config"].index == general[2] + 1, "CH+ again: Player's")
scr["config"].index = general[2] + 2
scr.prev_section()
check(scr["config"].index == general[2] + 1,
      "CH- inside a section: its first row")
scr.prev_section()
check(scr["config"].index == general[1] + 1, "CH- again: the one before")
scr["config"].index = 0
scr.gnm3u()
check(scr["config"].index == 0, "OK on a title: nothing")
check(any("section" in plugin.to_text(t).lower()
      for _k, t in scr.help_rows()), "HELP says CH+ / CH-")
check("nextBouquet" in scr.widgets["section_keys"].actions and
      "prevBouquet" in scr.widgets["section_keys"].actions,
      "CH+ / CH- mapped")

print("== Reload List and Check for update")
from harness import NOTES                       # noqa: E402
restarts = []
plugin.restart_proxy_in_background = lambda **k: restarts.append(k)
s = Session()
scr = make(plugin.vavoo_config, s)
scr["config"].index = labels.index("Reload List")
scr.gnm3u()
check(s.opened and s.opened[-1][0] is plugin.MessageBox,
      "Reload List asks first")
scr.reload_list(False)
check(not restarts, "No: nothing")
scr.reload_list(True)
check(restarts == [{"fresh": True}],
      "Yes: the proxy restarts for a new list (%r)" % restarts)
results = {}
plugin.check_remote_installer_version = lambda: results["now"]
threads = []
real_thread = plugin.threading.Thread


class NowThread(object):
    def __init__(self, target=None, **k):
        self.target = target

    def start(self):
        threads.append(self)
        self.target()


plugin.threading.Thread = NowThread
real_call = plugin.reactor.callFromThread
plugin.reactor.callFromThread = lambda fn, *a: fn(*a)
offered = []
real_offer = plugin.offer_update
plugin.offer_update = lambda *a: offered.append(a)
try:
    scr["config"].index = labels.index("Check for update")
    results["now"] = (plugin.__version__, "", "#!/bin/sh")
    scr.gnm3u()
    check(threads and u"latest version" in plugin.to_text(NOTES[-1]),
          "the same version: says it is the latest (%r)" % NOTES[-1])
    results["now"] = (None, None, None)
    scr.check_update()
    check(u"Could not check" in plugin.to_text(NOTES[-1]),
          "no answer: says so")
    results["now"] = ("99.0", "new", "#!/bin/sh\necho")
    scr.check_update()
    check(offered and offered[-1][1:] == ("99.0", "new", "#!/bin/sh\necho"),
          "a newer one: offered (UpdatePopup, then the installer)")
    scr._closed = True
    offered[:] = []
    scr.check_update()
    check(not offered, "the settings left meanwhile: nothing opens")
finally:
    plugin.threading.Thread = real_thread
    plugin.reactor.callFromThread = real_call
    plugin.offer_update = real_offer

print("== a change in a row that goes away is kept")
scr = make(plugin.vavoo_config, Session())
real_current = plugin.current_theme
real_back = cfg.back
plugin.current_theme = lambda: "classic"
cfg.back = El("oktus")
scr.createSetup()
check(any(r[1] is cfg.back for r in scr["config"].list),
      "Classic: the Background row")
cfg.back.value = "kiddac"
plugin.current_theme = lambda: "prism"
scr.createSetup()
check(not any(r[1] is cfg.back for r in scr["config"].list),
      "another theme: the row is gone")
check(scr._settings_changed(), "the change still counts (GREEN says Save)")
scr.save()
check(cfg.back.saved == "kiddac", "GREEN: saved although gone")
cfg.back.value = "oktus"
plugin.current_theme = lambda: "classic"
scr2 = make(plugin.vavoo_config, Session())
plugin.current_theme = lambda: "prism"
scr2.createSetup()
scr2.extnok(True)
check(cfg.back.value == "kiddac",
      "leaving without saving: a change in a gone row is undone too")
plugin.current_theme = real_current
cfg.back = real_back

print("== the welcome: only a new install")
# (the faked Enigma2 config gives the old parental-PIN setting a value,
# which the import moved into a PIN: none here, as on a new box)
store.set_pin("")
cfg.welcome_done = El(False)
cfg.countries_asked = El(False)
store.clear_favourites()
check(plugin.welcome_needed() is True, "nothing on the box: welcome")
store.add_favourite(
    u"RAI 1",
    "http://127.0.0.1:4323/vavoo?channel=r1",
    "Italy",
    "it")
check(plugin.welcome_needed() is False and cfg.welcome_done.value is True,
      "favourites on the box: no welcome, marked as done")
store.clear_favourites()
cfg.welcome_done = El(False)
cfg.countries_asked = El(True)
check(plugin.welcome_needed() is False, "countries chosen before: no welcome")

print("== the welcome's steps")
cfg.countries_asked = El(False)
cfg.welcome_done = El(False)
cfg.theme = El("prism")
plugin.proxy_countries = lambda: ["Italy", "France"]
done = []
s = Session()
del MENUS[:]
del MENU_CANCELS[:]
plugin.run_welcome(s, lambda: done.append(1))
title, entries, choose = MENUS[-1]
check(
    "Welcome" in plugin.to_text(title) and [
        k for _l,
        k in entries] == [
            "prism",
            "halo",
            "orbit",
            "classic"],
    "first the look: %s" % [
        k for _l,
        k in entries])
check(plugin.to_text(entries[0][0]).startswith(u"✓"), "the one in use ticked")
choose("halo")
check(cfg.theme.value == "halo" and cfg.theme.saved ==
      "halo", "Halo chosen and saved")
cls, _a, _k, cb = s.opened[-1]
check(cls is plugin.VavooCountries and _a == (
    None, True), "then Choose countries (first run)")
cb(True)
cls, a, _k, cb = s.opened[-1]
check(cls.__name__ == "MessageBox" and "PIN" in plugin.to_text(
    a[0]), "then: a PIN for the adult channels?")
cb(True)
cls, _a, _k, cb = s.opened[-1]
check(cls is plugin.VavooPin, "the PIN pad")
cb("4321")
cls, _a, _k, cb = s.opened[-1]
cb("4321")
check(
    store.has_pin() and done == [1] and cfg.welcome_done.value is True and cfg.countries_asked.value is True,
    "PIN set, done, never again")
store.set_pin("")

cfg.welcome_done = El(False)
cfg.theme = El("prism")
done = []
s = Session()
plugin.run_welcome(s, lambda: done.append(1))
MENU_CANCELS[-1]()
check(
    done == [1] and cfg.theme.value == "prism" and cfg.welcome_done.value is True,
    "EXIT on the look: straight to the main list, marked as done")
cfg.welcome_done = El(False)
done = []
s = Session()
plugin.run_welcome(s, lambda: done.append(1))
MENUS[-1][2]("orbit")
s.opened[-1][3](False)              # Choose countries: Back
s.opened[-1][3](False)              # no PIN
check(done == [1] and not store.has_pin(),
      "Back on the countries, No to the PIN: done, no PIN")
plugin.proxy_countries = lambda: []
cfg.welcome_done = El(False)
done = []
s = Session()
plugin.run_welcome(s, lambda: done.append(1))
MENUS[-1][2]("classic")
check(s.opened[-1][0].__name__ == "MessageBox",
      "no countries known yet: straight to the PIN question")

print("== before the main list, in the chosen look")
cfg.welcome_done = El(False)
calls = []
plugin.run_welcome = lambda session, on_done: calls.append(on_done)
plugin.welcome_needed = lambda: True
start = make(plugin.startVavoo, Session())
start.clsgo()
check(
    calls and not any(
        c[0] is plugin.MainVavoo for c in start.session.opened),
    "the start screen runs the welcome first, the main list not open yet")
calls[0]()
check(any(c[0] is plugin.MainVavoo for c in start.session.opened)
      and start.closed_with, "then the main list, and the start screen closes")
plugin.cfg.theme = harness.V("halo")
plugin._theme_skin_cache.clear()
main = make(plugin.MainVavoo, Session())
check(
    "halo" in (
        main.skin or ""),
    "the main list in the look chosen a moment ago (no reopening)")
finish()
