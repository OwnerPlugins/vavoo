# -*- coding: utf-8 -*-
"""The guide that works for you, as in the Android app
(pQu4k3r/vavoo_android: Themes.kt, Rules.kt, OnNowActivity.kt):

- what a programme is (Sport, Movies, Series, News, Kids, Documentaries)
  from the guide's categories, else from its channel - "On now";
- alerts (a word: every programme whose title holds it gets a reminder
  or a recording) and series (every episode of a title on one channel,
  recorded): scan() turns them into timers.

No Enigma2 imports (like vavoo_store.py): the screens and the reminders
service pass in what scan() needs (the channels, their programmes, how
a timer is set), and the tests pass in fakes. The rules themselves are
kept by vavoo_store (vavoo_rules.json).
"""
from __future__ import absolute_import, division, print_function

import re
import sys
import time
import unicodedata

PY2 = sys.version_info[0] == 2
if PY2:
    text_type = unicode  # noqa: F821
else:
    text_type = str

# The countries whose guides "On now" shows and the alerts look through
# (each guide is held in memory: vUtils keeps three).
MAX_COUNTRIES = 3
# Timers one rule may set in one look (an alert for "news" would set
# hundreds).
MAX_PER_SCAN = 12
# How often the guides are looked through while there are rules.
SCAN_EVERY = 6 * 3600
# How far ahead a look reaches (the guides hold 24 h).
SCAN_AHEAD = 24 * 3600
# A programme starting sooner than this is left (too late for it).
SCAN_SOON = 60

SPORT, MOVIES, SERIES, NEWS, KIDS, DOCS = (
    "sport", "movies", "series", "news", "kids", "docs")
THEMES = (SPORT, MOVIES, SERIES, NEWS, KIDS, DOCS)


def to_text(value):
    if value is None:
        return u""
    if isinstance(value, text_type):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", "ignore")
    return text_type(value)


def fold(text):
    """Lower case, no accents, single spaces: "Fórmula 1" finds
    "FORMULA 1" (Themes.fold / Rules.fold)."""
    plain = unicodedata.normalize("NFKD", to_text(text).lower())
    plain = u"".join(c for c in plain if not unicodedata.combining(c))
    return u" ".join(plain.split())


# ----------------------------------------------------------------- themes
#
# The app's tables (Themes.kt), folded: lower case, no accents. Checked
# in this order - "serial animowany" is for children, "News &
# Documentary" news, "film dokumentalny" a documentary, "serie" what is
# left. Every feed writes its categories in its own language.

def _words(*words):
    return tuple(fold(w) for w in words)


CATEGORY_WORDS = (
    (KIDS, _words(
        u"kinder", u"kids", u"child", u"enfant", u"jeunesse", u"infantil",
        u"bambin", u"ragazzi", u"cartoni", u"cartoon", u"animat", u"animac",
        u"animow", u"anime", u"dessin anim", u"desene", u"zeichentrick",
        u"dzieci", u"cocuk", u"babies", u"bimbi", u"under 5", u"preschool",
        u"детск", u"мульт", u"παιδ", u"κινουμ", u"djec", u"crtan",
        u"femij", u"анимац")),
    (SPORT, _words(
        u"sport", u"spor ", u"futebol", u"futbol", u"football", u"fussball",
        u"calcio", u"voetbal", u"pilk", u"piłk", u"fußball", u"soccer",
        u"tennis", u"tenis", u"basket", u"formula", u"motogp", u"ciclismo",
        u"cycling", u"boxe", u"boxing", u"deporte", u"desporto", u"esporte",
        u"golf", u"rugby", u"hockey", u"wrestling", u"athlet", u"atletica",
        u"спорт", u"футбол", u"αθλητ", u"ποδοσφ", u"nogomet", u"fudbal")),
    (NEWS, _words(
        u"news", u"nachrichten", u"journal", u"noticia", u"noticiario",
        u"informa", u"notiziario", u"stiri", u"nieuws", u"weer ", u"meteo",
        u"weather", u"wetter", u"actualit", u"publicyst", u"world affairs",
        u"telegiornale", u"haber", u"vijesti", u"lajme", u"новост",
        u"ειδησ", u"ενημερω", u"новини")),
    (DOCS, _words(
        u"document", u"dokument", u"docu", u"factual", u"nature", u"natur",
        u"wildlife", u"dieren", u"animal", u"histor", u"storia", u"science",
        u"scienz", u"ciencia", u"wissen", u"documentar", u"doku",
        u"документ", u"ντοκιμαντ")),
    (MOVIES, _words(
        u"film", u"movie", u"cinema", u"kino", u"pelicula", u"feature",
        u"thriller", u"western", u"horror", u"фильм", u"кино", u"ταινια",
        u"филм")),
    (SERIES, _words(
        u"serie", u"serial", u"sitcom", u"fiction", u"telenovela", u"soap",
        u"dizi", u"сериал", u"σειρα", u"drama")),
)

# A channel's name or sub-category, when the guide says nothing.
CHANNEL_WORDS = (
    (KIDS, _words(
        u"kids", u"junior", u"cartoon", u"disney", u"nick", u"boomerang",
        u"baby", u"kinder", u"cartoni", u"rai yoyo", u"rai gulp", u"clan",
        u"panda", u"jim jam", u"duck", u"toon", u"детск", u"мульт")),
    (DOCS, _words(
        u"discovery", u"nat geo", u"national geographic", u"history",
        u"docu", u"planet", u"animal", u"focus", u"explorer",
        u"viasat nature", u"arte")),
    (SPORT, _words(
        u"sport", u"dazn", u"espn", u"eurosport", u"eleven", u"arena",
        u"golf", u"tennis", u"bein", u"match", u"nova sport",
        u"polsat sport", u"canal+ sport", u"спорт")),
    (NEWS, _words(
        u"news", u"cnn", u"tg24", u"rainews", u"n-tv", u"welt",
        u"euronews", u"bfm", u"franceinfo", u"24h", u"cnbc", u"bloomberg",
        u"sic noticias", u"cmtv", u"rtp3", u"tvn24", u"haber", u"новост")),
    (MOVIES, _words(
        u"cinema", u"movie", u"film", u"kino", u"cine", u"paramount", u"hbo",
        u"tcm", u"кино")),
    (SERIES, _words(
        u"series", u"serie", u"fox", u"axn", u"comedy", u"crime", u"warner",
        u"sony", u"сериал")),
)

# (an adult programme is no theme: never shown by one)
ADULT = _words(u"erot", u"adult", u"xxx", u"porn")


def _find(text, table):
    if not text.strip():
        return None
    for theme, words in table:
        for word in words:
            if word in text:
                return theme
    return None


def is_adult(category):
    folded = fold(category)
    return any(word in folded for word in ADULT)


def theme_of(category, channel_name=u"", sub_category=u""):
    """The programme's theme: its categories first, then its channel
    (name and catalog sub-category). None: none of them, or adult."""
    cat = fold(category)
    if any(word in cat for word in ADULT):
        return None
    found = _find(u" " + cat + u" ", CATEGORY_WORDS)
    if found:
        return found
    channel = fold(to_text(channel_name) + u" " + to_text(sub_category))
    if any(word in channel for word in ADULT):
        return None
    return _find(u" " + channel + u" ", CHANNEL_WORDS)


def first_category(category):
    """The first of a programme's categories ("Sport / Football" ->
    "Sport"), as the app shows it."""
    return to_text(category).split(u" / ")[0].strip()


# ------------------------------------------------------------- the rules

def word_in(word, title):
    """`word` in `title` as a whole word or the start of one ("benfica"
    in "SL Benfica - Porto", not "fica")."""
    w = fold(word)
    if not w:
        return False
    t = fold(title)
    i = t.find(w)
    while i >= 0:
        if i == 0 or not t[i - 1].isalnum():
            return True
        i = t.find(w, i + 1)
    return False


_SERIES_FOLLOW = (u" ", u":", u"-", u"(", u",", u".", u"\u2013")


def same_series(rule_text, title):
    """The same series: the same title, or it followed by the episode's
    ("Title: Part 2", "Title - S2")."""
    r = fold(rule_text)
    t = fold(title)
    if not r:
        return False
    return t == r or (t.startswith(r) and t[len(r):len(r) + 1]
                      in _SERIES_FOLLOW)


_SOURCE_TAG = re.compile(u"\\s+\\.[A-Za-z0-9]{1,3}$", re.U)


def channel_key(name):
    """A channel's name without its source tag ("SIC .b" -> "sic"):
    the same channel from another source is the same channel."""
    return fold(_SOURCE_TAG.sub(u"", to_text(name)))


def rank_countries(favourites, recent, visible, code_of, is_locked,
                   max_count=MAX_COUNTRIES):
    """The countries "On now" shows and the alerts look through, as
    (name, code): the favourites' and recently watched channels'
    (most first), then the ones shown in the list when they are few
    or there are none of those - never a locked one, nor one with no
    country code (no guide). favourites / recent: entries with
    "country_name"; visible: the list's country names."""
    visible = [to_text(v) for v in visible or ()]
    known = set(v.lower() for v in visible)
    rank = {}
    order = []
    for entry in list(favourites or ()) + list(recent or ()):
        name = to_text(entry.get("country_name") or
                       entry.get("country") or u"").strip()
        if not name or (known and name.lower() not in known):
            continue
        if name not in rank:
            order.append(name)
            rank[name] = 0
        rank[name] += 1
    out = sorted(order, key=lambda n: (-rank[n], order.index(n)))
    if len(visible) <= max_count or not out:
        for name in visible:
            if name not in out:
                out.append(name)
    result = []
    for name in out:
        code = to_text(code_of(name) or u"").lower()
        if len(code) != 2 or is_locked(name):
            continue
        result.append((name, code))
        if len(result) >= max_count:
            break
    return result


def scan(rules, countries, channels_of, programmes_of, set_timer,
         has_timer, done, now=None, tick=None):
    """Sets the timers the rules ask for, from the guides (Rules.scan).
    Blocking (programmes_of may download a guide): a background thread.

    rules: vavoo_store.load_rules(); countries: [(name, code)] the
    alerts look through; channels_of(name, code) -> [channel] (dicts:
    name, url, country, country_code, logo; the ones behind the PIN
    left out); programmes_of(channel) -> [(start, stop, title, ...)];
    set_timer(action, channel, programme) -> bool; has_timer(channel,
    start) -> bool; done: {key: stop}, changed in place (a programme a
    rule has set a timer for: not again, also when the user cancelled
    it); tick(): called each turn (vUtils._Breather), may raise to stop.
    Returns how many timers were set."""
    now = time.time() if now is None else now
    alerts = [r for r in rules if r.get("kind") == "alert"]
    series = [r for r in rules if r.get("kind") == "series"]
    per_rule = {}
    count = [0]

    def wanted(rule, channel, programme, key):
        if per_rule.get(rule["id"], 0) >= MAX_PER_SCAN or key in done:
            return
        done[key] = int(programme[1])
        if has_timer(channel, programme[0]):
            return
        if set_timer(rule.get("action") or "remind", channel, programme):
            per_rule[rule["id"]] = per_rule.get(rule["id"], 0) + 1
            count[0] += 1

    def coming(programmes):
        for programme in programmes or ():
            if tick is not None:
                tick()
            if programme[0] <= now + SCAN_SOON or \
                    programme[0] > now + SCAN_AHEAD:
                continue
            if not to_text(programme[2]).strip():
                continue
            yield programme

    # a series: its own channel (the rule keeps it)
    for rule in series:
        channel = {"name": rule.get("name") or u"", "url": rule["url"],
                   "country": rule.get("country") or u"",
                   "country_code": rule.get("country_code") or u"",
                   "logo": rule.get("logo") or u""}
        for programme in coming(programmes_of(channel)):
            if same_series(rule["text"], programme[2]):
                wanted(rule, channel, programme,
                       u"s|%s|%s|%d" % (rule["id"], channel["url"],
                                        int(programme[0])))
    # alerts: every channel of the countries; once per programme, also
    # when two channels (or two sources) show it
    if alerts:
        for name, code in countries:
            for channel in channels_of(name, code) or ():
                if tick is not None:
                    tick()
                for programme in coming(programmes_of(channel)):
                    for rule in alerts:
                        if word_in(rule["text"], programme[2]):
                            wanted(rule, channel, programme,
                                   u"a|%s|%d" % (fold(programme[2]),
                                                 int(programme[0])))
                            break
    return count[0]
