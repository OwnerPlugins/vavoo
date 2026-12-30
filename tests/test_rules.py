# -*- coding: utf-8 -*-
"""The guide that works for you (2.00): a programme's theme, the
alerts and series (vavoo_rules + vavoo_store's rules), the look
through the guides (scan(), _RulesScan), where rules are made (the
search's MENU, the guide's "Record every episode", Recordings) and the
guide keeping the programmes' categories."""
from __future__ import print_function
import io
import json
import os
import time

from harness import (plugin, store, check, finish, make, row_text, Session,
                     MENUS)
import vavoo.vavoo_rules as vr

vu = plugin.vUtils
NOW = 1700000000
URL1 = "http://127.0.0.1:4323/vavoo?channel=sic"
URL2 = "http://127.0.0.1:4323/vavoo?channel=rtp1"
URL3 = "http://127.0.0.1:4323/vavoo?channel=xxx"

print("1. A programme's theme (Themes.kt)")
check(vr.theme_of(u"Desporto / Futebol") == vr.SPORT, "Desporto: sport")
check(vr.theme_of(u"Fußball") == vr.SPORT, u"Fußball: sport (folded)")
check(vr.theme_of(u"serial animowany") == vr.KIDS,
      "serial animowany: kids before series (the order)")
check(vr.theme_of(u"News & Documentary") == vr.NEWS,
      "News & Documentary: news before documentaries")
check(vr.theme_of(u"film dokumentalny") == vr.DOCS,
      "film dokumentalny: a documentary before a film")
check(vr.theme_of(u"Série") == vr.SERIES, u"Série: series (no accent)")
check(vr.theme_of(u"Νέα / Ειδήσεις") == vr.NEWS, "Greek news")
check(vr.theme_of(u"Erotik") is None, "adult: no theme")
check(vr.theme_of(u"", u"Eurosport 1") == vr.SPORT,
      "no category: the channel's name")
check(vr.theme_of(u"", u"RTP 1", u"Kids") == vr.KIDS,
      "no category: the catalog's sub-category")
check(vr.theme_of(u"", u"Canal Adult") is None,
      "an adult channel: no theme")
check(vr.theme_of(u"Magazine", u"RTP 1") is None, "nothing: None")
check(vr.theme_of(u"Talk Spor ") == vr.SPORT,
      "a word at the end ('spor ' needs the space)")
check(vr.first_category(u"Sport / Football") == u"Sport",
      "the first category shown")
check(vr.is_adult(u"Adult / XXX") and not vr.is_adult(u"Sport"),
      "is_adult()")

print("2. Words and series (Rules.kt)")
check(vr.word_in(u"benfica", u"SL Benfica - Porto"),
      "a whole word: found")
check(not vr.word_in(u"fica", u"SL Benfica - Porto"),
      "inside a word: not")
check(vr.word_in(u"formula 1", u"FÓRMULA 1: GP Mónaco"),
      "accents and case folded")
check(vr.word_in(u"bayern", u"FC Bayern-München"), "the start of a word")
check(not vr.word_in(u"", u"anything"), "no word: nothing")
check(vr.same_series(u"Telejornal", u"Telejornal"), "the same title")
check(vr.same_series(u"Lost", u"Lost: Part 2") and
      vr.same_series(u"Lost", u"Lost - S2") and
      vr.same_series(u"Lost", u"LOST (ep. 4)"), "followed by the episode")
check(not vr.same_series(u"Lost", u"Lostprophets"),
      "a longer word: another series")
check(vr.channel_key(u"SIC .b") == vr.channel_key(u"sic"),
      "the source tag dropped")

print("3. The countries looked through (guideCountries)")
favs = [{"country_name": u"Portugal"}, {"country_name": u"Portugal"},
        {"country_name": u"Spain"}]
recent = [{"country_name": u"France"}, {"country_name": u"Italy"}]
codes = {u"Portugal": "pt", u"Spain": "es", u"France": "fr",
         u"Italy": "it", u"Arabia": ""}
visible = [u"Arabia", u"France", u"Italy", u"Portugal", u"Spain"]
got = vr.rank_countries(favs, recent, visible, codes.get, lambda n: False)
check(got == [(u"Portugal", "pt"), (u"Spain", "es"), (u"France", "fr")],
      "favourites (most first), then the recently watched; 3 at most %r"
      % got)
got = vr.rank_countries(favs, recent, visible, codes.get,
                        lambda n: n == u"Spain")
check((u"Spain", "es") not in got, "a locked country left out")
got = vr.rank_countries([], [], [u"Arabia", u"Italy"], codes.get,
                        lambda n: False)
check(got == [(u"Italy", "it")],
      "none of those: the list's own (no code: no guide) %r" % got)
got = vr.rank_countries([{"country_name": u"Hidden"}], [], [u"Italy"],
                        lambda n: "hi" if n == u"Hidden" else "it",
                        lambda n: False)
check(got == [(u"Italy", "it")], "a hidden country's favourite: not %r" % got)

print("4. The rules kept (vavoo_store)")
for r in store.load_rules():
    store.remove_rule(r["id"])
a = store.add_rule(store.RULE_ALERT, u"  Benfica  ", store.KIND_REMIND)
check(a is not None and a["text"] == u"Benfica" and a["action"] == "remind",
      "an alert, its text tidied")
a2 = store.add_rule(store.RULE_ALERT, u"BENFICA", store.KIND_RECORD)
check(len(store.load_rules()) == 1 and store.load_rules()[0]["action"] ==
      "record", "the same word again replaces it")
s = store.add_rule(store.RULE_SERIES, u"Telejornal", store.KIND_REMIND,
                   URL2, u"RTP 1", u"Portugal", u"pt")
check(s is not None and s["action"] == "record",
      "a series is always recorded")
check(store.add_rule(store.RULE_SERIES, u"X") is None,
      "a series needs its channel")
check(store.add_rule("other", u"X") is None and
      store.add_rule(store.RULE_ALERT, u"   ") is None,
      "a wrong kind / an empty text: refused")
check(store.series_rule(URL2, u"telejornal")["id"] == s["id"],
      "series_rule(): the channel's title")
check(store.series_rule(URL1, u"Telejornal") is None,
      "...on another channel: none")
ids = set(r["id"] for r in store.load_rules())
check(len(ids) == 2, "ids unique")
check(store.rules_file() in [os.path.join(store.DATA_DIR, n)
                             for n in store.RESET_FILES],
      "vavoo_rules.json is a factory reset's")

# a broken / hand-edited file
with io.open(store.rules_file(), "w", encoding="utf-8") as f:
    f.write(u'{"rules": [{"kind": "alert", "text": "ok", "id": 5},'
            u' {"kind": "alert", "text": "dup", "id": 5}, "junk", 3,'
            u' {"kind": "alert"}, {"kind": "series", "text": "no url"}],'
            u' "done": {"a|x|1": "nope", "a|y|2": 1999999999}}')
rules = store.load_rules()
check([r["text"] for r in rules] == [u"ok", u"dup"] and
      len(set(r["id"] for r in rules)) == 2,
      "a broken file: the good rules kept, ids made unique")
check(store.rules_done(NOW) == {u"a|y|2": 1999999999},
      "...and the good 'done' entries")
with io.open(store.rules_file(), "w", encoding="utf-8") as f:
    f.write(u"[not json")
check(store.load_rules() == [], "not JSON: no rules")
store.add_rule(store.RULE_ALERT, u"Benfica", store.KIND_RECORD)
store.add_rule(store.RULE_SERIES, u"Telejornal", store.KIND_RECORD,
               URL2, u"RTP 1", u"Portugal", u"pt")

print("5. In the backup")
backup = store.build_backup({}, "2.00")
check([r["text"] for r in backup["rules"]] == [u"Benfica", u"Telejornal"],
      "the rules in the backup")
for r in store.load_rules():
    store.remove_rule(r["id"])
store.restore_backup(json.loads(json.dumps(backup)))
check([r["text"] for r in store.load_rules()] == [u"Benfica", u"Telejornal"],
      "restored")
older = dict(backup)
del older["rules"]
store.restore_backup(older)
check(len(store.load_rules()) == 2, "an older backup (no rules): kept")

print("6. scan(): the timers the rules ask for")


def prog(start_h, title, length=3600):
    s = NOW + int(start_h * 3600)
    return (s, s + length, title, u"", u"")


GUIDE = {
    URL1: [prog(-0.5, u"Benfica - Porto (live)"), prog(2, u"SL Benfica"),
           prog(4, u"Benfica - Porto")],
    URL2: [prog(0.01, u"Telejornal"), prog(3, u"Telejornal"),
           prog(5, u"Telejornal: edição"), prog(26, u"Telejornal")],
    URL3: [prog(2, u"Benfica XXX")],
}
CHANNELS = {u"Portugal": [
    {"name": u"SIC", "url": URL1, "country_name": u"Portugal",
     "country_code": "pt"},
    {"name": u"SIC .b", "url": URL1 + "b", "country_name": u"Portugal",
     "country_code": "pt"}]}
GUIDE[URL1 + "b"] = GUIDE[URL1]
timers = []


def set_timer(action, channel, programme):
    timers.append((action, channel["url"], programme[2], programme[0]))
    return True


def has_timer(channel, start):
    return any(t[1] == channel["url"] and t[3] == start for t in timers)


rules = store.load_rules()
done = {}
n = vr.scan(rules, [(u"Portugal", "pt")],
            lambda name, code: CHANNELS.get(name, []),
            lambda channel: GUIDE.get(channel["url"], []),
            set_timer, has_timer, done, NOW)
alerts = [t for t in timers if t[1].startswith(URL1)]
series = [t for t in timers if t[1] == URL2]
check(sorted(t[2] for t in alerts) == [u"Benfica - Porto", u"SL Benfica"],
      "an alert: the programmes to come with the word, once each (two "
      "sources) %r" % alerts)
check(all(t[0] == "record" for t in alerts), "...recorded (its action)")
check(sorted(t[2] for t in series) == [u"Telejornal",
                                       u"Telejornal: edição"] and
      all(t[3] > NOW + 60 for t in series),
      "a series: its episodes on its channel - not one starting now, not "
      "beyond 24 h %r" % series)
check(n == len(timers) == 4, "4 timers set (%d)" % n)
before = len(timers)
del timers[:]
n = vr.scan(rules, [(u"Portugal", "pt")],
            lambda name, code: CHANNELS.get(name, []),
            lambda channel: GUIDE.get(channel["url"], []),
            set_timer, has_timer, done, NOW)
check(n == 0 and not timers,
      "looked again: none again (also the ones cancelled meanwhile)")
del timers[:]
GUIDE[URL1] = [prog(1 + i * 0.5, u"Benfica %d" % i, 1800)
               for i in range(30)]
GUIDE[URL1 + "b"] = []
n = vr.scan([r for r in rules if r["kind"] == "alert"],
            [(u"Portugal", "pt")],
            lambda name, code: CHANNELS.get(name, []),
            lambda channel: GUIDE.get(channel["url"], []),
            set_timer, has_timer, {}, NOW)
check(n == vr.MAX_PER_SCAN == 12, "12 timers at most per rule (%d)" % n)

print("7. _RulesScan.scan(): the plugin's look")
for r in store.load_rules():
    store.remove_rule(r["id"])
store.add_rule(store.RULE_ALERT, u"Benfica", store.KIND_REMIND)
store.add_rule(store.RULE_SERIES, u"Telejornal", store.KIND_RECORD,
               URL2, u"RTP 1", u"Portugal", u"pt")
for t in store.load_timers():
    store.remove_timer(t["id"])
REAL = (plugin.guide_country_names, plugin.country_channels,
        plugin.channel_programmes)
NOWT = time.time()


def prog_t(start_h, title):
    s = int(NOWT + start_h * 3600)
    return (s, s + 3600, title, u"", u"")


LIVE = {URL1: [prog_t(2, u"Benfica - Porto")],
        URL2: [prog_t(3, u"Telejornal")],
        URL3: [prog_t(2, u"Benfica XXX")]}
asked = {}


def fake_channels(name, code, locked=None):
    asked["locked"] = locked
    rows = [{"name": u"SIC", "url": URL1, "country_name": name,
             "country_code": code, "logo": "", "category": u""},
            {"name": u"XXX Benfica", "url": URL3, "country_name": name,
             "country_code": code, "logo": "", "category": u"Adult"}]
    return [r for r in rows if locked is None or
            not locked(r["name"], name, r["category"])]


plugin.guide_country_names = lambda max_count=3: [(u"Portugal", "pt")]
plugin.country_channels = fake_channels
plugin.channel_programmes = lambda channel, a, b: LIVE.get(channel["url"], [])
store.set_pin("1234")
store.set_option("adult", True)
started = []
real_start = plugin.REMINDERS.start
plugin.REMINDERS.start = lambda session=None: started.append(1)
n = plugin.RULES.scan()
got = sorted((t["kind"], t["title"], t["url"]) for t in store.load_timers())
check(got == [("record", u"Telejornal", URL2),
              ("remind", u"Benfica - Porto", URL1)],
      "the timers set in vavoo_timers.json, the locked channel left out %r"
      % got)
check(asked["locked"] == store.is_channel_locked,
      "the PIN's channels left out (is_channel_locked)")
check(n == 2 and started, "2 set; the reminders service started")
store.set_pin("")
plugin.guide_country_names, plugin.country_channels, \
    plugin.channel_programmes = REAL
plugin.REMINDERS.start = real_start

print("8. _RulesScan.tick(): when it looks")
threads = []


class T(object):
    def __init__(self, target=None):
        self.target = target
        self.daemon = True

    def start(self):
        threads.append(self.target)


scan_ = plugin._RulesScan()
real_thread = plugin.threading.Thread
plugin.threading.Thread = T
up = [50.0]
real_uptime = store.uptime
store.uptime = lambda: up[0]
plugin.vUtils.stream_playing = lambda *a, **k: False
plugin.vUtils.is_proxy_ready = lambda *a, **k: True
plugin.vUtils.read_meminfo = lambda *a, **k: {"MemAvailable": 900000}
scan_.tick()
check(not threads, "not in the first 2 minutes after the start")
up[0] = 200.0
scan_.tick()
check(len(threads) == 1 and scan_.busy, "then a look (thread vv-rules)")
scan_.tick()
check(len(threads) == 1, "one at a time")
scan_.scan = lambda now=None: 3
threads.pop()()
check(not scan_.busy, "done")
up[0] = 200.0 + 3600
scan_.tick()
check(not threads, "not again within 6 h")
done_counts = []
scan_.now(lambda count: done_counts.append(count))
check(len(threads) == 1, "a rule made: at once")
plugin.reactor.callFromThread = lambda fn, *a: fn(*a)
threads.pop()()
check(done_counts == [3], "on_done(count) on the GUI thread")
up[0] = 200.0 + 3600 + vr.SCAN_EVERY
plugin.vUtils.stream_playing = lambda *a, **k: True
scan_.tick()
check(not threads, "a stream plays: it waits")
scan_.now()
check(len(threads) == 1, "...but a look asked for goes")
threads.pop()()
up[0] += vr.SCAN_EVERY
plugin.vUtils.stream_playing = lambda *a, **k: False
plugin.vUtils.read_meminfo = lambda *a, **k: {"MemAvailable": 1000}
scan_.now()
check(not threads and scan_.asked, "little memory: not even then (kept)")
plugin.vUtils.read_meminfo = lambda *a, **k: {"MemAvailable": 900000}
for r in store.load_rules():
    store.remove_rule(r["id"])
scan_.tick()
check(not threads and not scan_.asked, "no rules: nothing to look for")
plugin.threading.Thread = real_thread
store.uptime = real_uptime

print("9. Where rules are made")
plugin.threading.Thread = T
plugin.RULES.now = lambda on_done=None: None
search = make(plugin.VavooSearch, Session(), None,
              [u"SIC###" + URL1 + "###Portugal"], scope="all channels")
search.search_text = u"be"
del MENUS[:]
search.open_menu()
check(not MENUS, "the search's MENU: 3 letters at least")
search.search_text = u"  benfica  "
search.open_menu()
title, entries, choose = MENUS[-1]
check([k for _l, k in entries] == ["remind", "record"] and
      u"benfica" in plugin.to_text(title),
      "MENU: an alert for the text - Remind me / Record")
choose("record")
rules = store.load_rules()
check(len(rules) == 1 and rules[0]["text"] == u"benfica" and
      rules[0]["action"] == "record", "the alert made")
shown = []
plugin.show_keys = lambda session, rows: shown.extend(rows)
search.show_help()
check(any(k == "MENU" for k, _t in shown), "HELP lists MENU")

rec = make(plugin.VavooRecordings, Session())
rec.refresh(0)
rows = rec.widgets["menulist"].rows
check(rows and u"benfica" in plugin.to_text(row_text(rows[0])),
      "Recordings: the alert first %r" % [row_text(r) for r in rows])
del MENUS[:]
rec.ok()
title, entries, choose = MENUS[-1]
check([k for _l, k in entries] == ["delete"], "OK on it: delete the alert")
choose("delete")
check(store.load_rules() == [], "deleted")
typed = []
rec.session = Session()
rec.new_alert()
cls, args, kw, cb = rec.session.opened[-1]
check(cls.__name__ == "VirtualKeyBoard" or "Keyboard" in str(cls),
      "YELLOW: the keyboard")
del MENUS[:]
cb(u"Formula 1")
title, entries, choose = MENUS[-1]
choose("remind")
check([r["text"] for r in store.load_rules()] == [u"Formula 1"],
      "...then Remind me / Record: the alert")
rec.refresh(0)
rows = rec.widgets["menulist"].rows
rec.widgets["menulist"].moveToIndex(0)
rec.delete()
rec.delete()
check(store.load_rules() == [], "GREEN twice deletes a rule too")
plugin.threading.Thread = real_thread

print("10. The guide keeps the categories")


def xmltv_time(t):
    return time.strftime("%Y%m%d%H%M%S +0000", time.gmtime(t))


xml = (u'<?xml version="1.0" encoding="UTF-8"?><tv>'
       u'<channel id="SIC.pt"><display-name>SIC</display-name></channel>'
       u'<programme channel="SIC.pt" start="%s" stop="%s"><title>Jogo</title>'
       u'<category lang="pt">Desporto</category><category>Futebol</category>'
       u'</programme>'
       u'<programme channel="SIC.pt" start="%s" stop="%s"><title>Nada</title>'
       u'</programme>'
       u'<programme channel="SIC.pt" start="%s" stop="%s"><title>Not</title>'
       u'<category>Informação</category><category>Notícias</category>'
       u'</programme></tv>' % (xmltv_time(NOW), xmltv_time(NOW + 3600),
                               xmltv_time(NOW + 3600),
                               xmltv_time(NOW + 7200),
                               xmltv_time(NOW + 7200),
                               xmltv_time(NOW + 9000))).encode("utf-8")
g = vu._parse_epg_guide(io.BytesIO(xml), "pt", NOW)
entries = g.programmes["SIC.pt"]
check(vu.programme_category(entries[0]) == u"Desporto / Futebol",
      "a programme's categories, joined: %r" % (entries[0],))
check(vu.programme_category(entries[1]) == u"",
      "none: ''")
check(vu.programme_category((1, 2, u"t", u"d")) == u"" and
      vu.programme_category(None) == u"", "a tuple of four / None: ''")
check(vr.theme_of(vu.programme_category(entries[0])) == vr.SPORT,
      "...and its theme")
check(plugin.to_text(vu.programme_category(entries[2])) ==
      u"Informação / Notícias" and
      vr.theme_of(vu.programme_category(entries[2])) == vr.NEWS,
      "accented categories joined (Python 2: text and bytes) %r" %
      (entries[2],))

finish()
