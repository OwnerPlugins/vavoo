# -*- coding: utf-8 -*-
"""On now (2.00, the app's OnNowActivity): the channels of your
countries with what is on now, by theme (LEFT / RIGHT, GREEN), by
country (YELLOW), OK plays them with the list as the player's, INFO
the guide; the guides load country by country in a thread; it closes
as Enigma2 closes it."""
from __future__ import print_function
import time

import harness
from harness import (plugin, check, finish, make, row_text, Session,
                     MENUS, NOTES, run_layout)

vu = plugin.vUtils
NOWT = time.time()
U = "http://127.0.0.1:4323/vavoo?channel="


def prog(title, category, start=-600, length=3600, desc=u""):
    return (int(NOWT + start), int(NOWT + start + length), title, desc,
            category)


CHANNELS = {
    u"Portugal": [
        (u"SPORT TV 1", prog(u"Benfica - Porto", u"Desporto / Futebol")),
        (u"RTP 1", prog(u"Telejornal", u"Informação")),
        (u"Hollywood", prog(u"Matrix", u"Filme", desc=u"Neo.")),
        (u"Panda", prog(u"Ruca", u"")),           # the channel says kids
        (u"Canal X", prog(u"Late", u"Adult")),    # adult: never shown
        (u"Old", prog(u"Ended", u"Filme", start=-7200)),   # over
        (u"Empty", None),
    ],
    u"Spain": [
        (u"La 1", prog(u"Telediario", u"Noticias")),
    ],
}
LOCKED = set([u"Hollywood"])
asked = []


def fake_channels(name, code, locked=None):
    asked.append((name, code))
    out = []
    for cname, _p in CHANNELS.get(name, []):
        if locked is not None and locked(cname, name, u""):
            continue
        out.append({"name": cname, "url": U + cname.replace(" ", "_"),
                    "logo": "", "country_name": name, "country_code": code,
                    "category": u"", "epg_id": ""})
    return out


def fake_now_next(name, code, channel_id=None):
    for cname, p in sum(CHANNELS.values(), []):
        if cname == name:
            return ("ok" if p else "no_programme"), p, None
    return "no_match", None, None


plugin.guide_country_names = lambda max_count=3: [(u"Portugal", "pt"),
                                                  (u"Spain", "es")]
plugin.country_channels = fake_channels
vu.lookup_now_next = fake_now_next
plugin.vavoo_store.needs_pin_for_channel = \
    lambda name, country=None, group=None: name in LOCKED

pending = harness.Pending().hold()
scr = make(plugin.VavooOnNow, Session())
run_layout(scr)
check(len(pending.threads) == 1, "the guides load in a thread")
check(u"Loading" in plugin.to_text(scr.widgets["statusbar"].text),
      "meanwhile: 'Loading the guides...'")
for failure in pending.run():
    check(False, "the loading: " + failure)
pending.release()
names = [row_text(r) for r in scr.widgets["menulist"].rows]
check(len(names) == 4, "4 programmes on now (locked, adult, over and "
      "empty left out): %r" % names)
check(u"Benfica - Porto" in names[0] and u"SPORT TV 1" in names[0],
      "a row: the programme  ·  the channel")
check(all(n.count(u"·") == 1 for n in names), "...one separator each")
values = [r for r in scr.widgets["menulist"].rows]
status = plugin.to_text(scr.widgets["statusbar"].text)
check(u"All" in status and u"4" in status and u"Portugal" in status and
      u"Spain" in status, "status: the theme, how many, the countries "
      "%r" % status)
desc = plugin.to_text(scr.widgets["description"].text)
check(u"Benfica - Porto" in desc and u"(Desporto)" in desc,
      "the description: times, title, the first category %r" % desc)

print("2. The themes")
a = scr.widgets["actions"].actions
a["right"]()
check(scr.theme == "sport", "RIGHT: Sport")
names = [row_text(r) for r in scr.widgets["menulist"].rows]
check(len(names) == 1 and u"Benfica" in names[0], "...only sport %r" % names)
a["right"]()
check(scr.theme == "movies" and not scr.widgets["menulist"].rows,
      "Movies: none (the film's channel is locked)")
check(u"Nothing found" in plugin.to_text(scr.widgets["statusbar"].text),
      "...says so")
a["left"]()
a["left"]()
check(scr.theme is None, "LEFT twice: All again")
a["left"]()
check(scr.theme == "docs", "LEFT from All: the last theme (round)")
check(plugin.VavooOnNow.last_theme == "docs",
      "the theme kept for the next opening")
del MENUS[:]
a["green"]()
title, entries, choose = MENUS[-1]
labels = [plugin.to_text(l) for l, _k in entries]
check(len(entries) == 7 and labels[0].startswith(u"All (4)") and
      any(l.startswith(u"News (2)") for l in labels) and
      any(l.startswith(u"Kids (1)") for l in labels) and
      labels[-1].startswith(u"Documentaries (0)") and u"✓" in labels[-1],
      "GREEN: the themes with their counts, ✓ on the one shown %r" % labels)
choose("news")
names = [row_text(r) for r in scr.widgets["menulist"].rows]
check(scr.theme == "news" and len(names) == 2, "News: 2 %r" % names)

print("3. The country")
del MENUS[:]
scr.widgets["actions"].actions["yellow"]()
title, entries, choose = MENUS[-1]
check([plugin.to_text(l).replace(u"  ✓", u"") for l, _k in entries] ==
      [u"All", u"Portugal", u"Spain"], "YELLOW: All and the countries")
choose(plugin.to_string(u"Spain"))
names = [row_text(r) for r in scr.widgets["menulist"].rows]
check(len(names) == 1 and u"Telediario" in names[0], "Spain's news")
check(u"Spain" in plugin.to_text(scr.widgets["statusbar"].text) and
      u"Portugal" not in plugin.to_text(scr.widgets["statusbar"].text),
      "the status names it")
del MENUS[:]
scr.widgets["actions"].actions["yellow"]()
MENUS[-1][2]("")
check(scr.country is None, "All countries again")

print("4. OK plays, INFO the guide")
played = []
plugin.play_entries = lambda session, screen, entries, index, \
    on_closed=None: played.append(([e["name"] for e in entries], index))
scr.widgets["menulist"].moveToIndex(1)
scr.widgets["actions"].actions["ok"]()
check(played and played[-1][1] == 1 and played[-1][0] == [u"RTP 1", u"La 1"],
      "OK: the channel, the list shown as the player's %r" % played)
scr.session = Session()
scr.open_guide()
cls, args, kw, cb = scr.session.opened[-1]
check(cls is plugin.VavooGuide and len(args[0]) == 2 and args[1] == 1,
      "INFO: the guide of the channels shown, from the highlighted one")
cb(("watch", 0))
check(played[-1] == ([u"RTP 1", u"La 1"], 0), "Watch in the guide plays it")
shown = []
plugin.show_keys = lambda session, rows: shown.extend(rows)
scr.show_help()
check(len(shown) >= 5, "HELP: its keys")

print("5. No countries")
plugin.guide_country_names = lambda max_count=3: []
empty = make(plugin.VavooOnNow, Session())
run_layout(empty)
check(not empty.widgets["menulist"].rows and u"favourites" in
      plugin.to_text(empty.widgets["statusbar"].text),
      "says how to have some")
empty.widgets["actions"].actions["ok"]()
del NOTES[:]
empty.widgets["actions"].actions["yellow"]()
check(NOTES, "YELLOW with fewer than 2 countries: a note")

print("6. Closed while loading, as Enigma2 closes it")
plugin.guide_country_names = lambda max_count=3: [(u"Portugal", "pt")]
pending = harness.Pending().hold()
late = make(plugin.VavooOnNow, Session())
run_layout(late)
harness.own_close(late)
harness.enigma2_close(late)
failures = pending.run()
pending.release()
check(not failures, "what it left running touches nothing: %r" % failures)

print("7. The main list's row and MENU")
opened = []
main = make(plugin.MainVavoo, Session())
main.session = Session()
main.open_on_now()
check(main.session.opened and main.session.opened[-1][0] is plugin.VavooOnNow,
      "open_on_now(): On now")
finish()
