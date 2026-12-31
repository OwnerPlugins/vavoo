#!/usr/bin/python
# -*- coding: utf-8 -*-
"""The programme guide (the app's EPG grid) and the reminders service."""
from __future__ import absolute_import, print_function
from .ui_settings import (
    open_settings)
from .ui_record import (
    LAG_WATCH, MEMORY_WATCH, RECORDINGS, VavooRecordings, recording_text,
    recordings_folder, rule_text)
from .ui_pick import (
    VavooPickScreen, ask_pin)
from .ui_base import (
    ACTIVE,
    NOW_PLAYING,
    THEME_WIDTH,
    _epg_channel_id,
    _in_standby,
    build_theme_skin,
    cfg,
    clock_text,
    current_theme,
    floor_half_hour,
    info_page_keys,
    large_text,
    list_keys,
    named,
    open_action_menu,
    programme_time,
    row_number,
    scaled_icon,
    show_keys,
    show_list,
    to_string,
    to_text)

import os
import time
import threading
from twisted.internet import reactor
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryPixmapAlphaTest, MultiContentEntryText
from enigma import (
    RT_HALIGN_LEFT,
    RT_VALIGN_CENTER,
    eListboxPythonMultiContent,
    eTimer,
    gFont
)
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from . import _
from . import vUtils
from . import vavoo_theme
from . import vavoo_record
from . import vavoo_rules
from . import vavoo_store
from . import vavoo_web
from .vUtils import debug, make_print, timer_connect
try:
    # blends a picture's soft edges (the initials tiles' round corners)
    from Components.MultiContent import MultiContentEntryPixmapAlphaBlend
except ImportError:
    MultiContentEntryPixmapAlphaBlend = MultiContentEntryPixmapAlphaTest
"""
#########################################################
#                                                       #
#  Vavoo Stream Live Plugin                             #
#  Created by Lululla (https://github.com/Belfagor2005) #
#  License: GPL-2.0-or-later                            #
#  https://www.gnu.org/licenses/gpl-2.0.html            #
#  Last Modified: 202600503                              #
#                                                       #
#  Credits:                                             #
#  - Original concept by Lululla                        #
#  - Background images by @oktus                        #
#  - Additional contributions by Qu4k3                  #
#  - Linuxsat-support.com & Corvoboys communities       #
#                                                       #
#  Free software: you may share and change it           #
#  under the GNU GPL, version 2 or later.               #
#  For modifications and redistribution,                #
#  please maintain this credit header.                  #
#########################################################
"""
# Import notification system
try:
    from .notification_system import (
        init_notification_system, quick_notify, set_notify_skin)
    NOTIFICATION_AVAILABLE = True
except ImportError as e:
    debug("Notification system not available: {}".format(e))
    NOTIFICATION_AVAILABLE = False

    def quick_notify(*args, **kwargs):
        pass

    def init_notification_system(*args, **kwargs):
        pass

    def set_notify_skin(*args, **kwargs):
        pass

print = make_print("PLUGIN")


def play_reminder(session, timer):
    """A reminder's "watch it": in the player if it is open (zapping
    there, the channel added to its list if needed), else from the
    main list, else the plugin opens and plays it once its list is
    in. The PIN is asked where needed, as for any channel."""
    channel = {"name": timer.get("name"), "url": timer.get("url"),
               "country_name": timer.get("country") or None,
               "country_code": timer.get("country_code") or None,
               "logo": timer.get("logo") or ""}
    player = ACTIVE.get("player")
    if player is not None and not getattr(player, "_closed", True):
        player.play_channel(channel)
        return
    main_screen = ACTIVE.get("main")
    if main_screen is not None and not getattr(main_screen, "_closed", True):
        main_screen._open_channel(channel)
        return
    ACTIVE["pending"] = channel
    from .plugin import main                # (plugin.py imports this module)
    main(session)


class _ReminderService(object):
    """The reminders going off at their programme's start (the app:
    0 minutes before), also with the plugin closed: started at session
    start (autostart()) and by the plugin, a 15-second eTimer like the
    sleep timer's. A window asks "watch it?" (30 s); in standby the
    reminder passes without a word."""

    TICK_MS = 15000
    ANSWER_SECONDS = 30

    def __init__(self):
        self.session = None
        self.timer = None

    def start(self, session=None):
        if session is not None:
            self.session = session
        if self.timer is None:
            self.timer = eTimer()
            self.timer_conn = timer_connect(self.timer, self.tick)
        try:
            vavoo_store.prune_timers()
        except Exception as e:
            debug("Reminders not pruned: {}".format(e))
        if not self.timer.isActive():
            self.timer.start(self.TICK_MS, False)
        try:
            # the remote in the browser reaches the screens through here
            register_web_remote()
        except Exception as e:
            debug("Remote not registered: {}".format(e))
        try:
            # "[PERF] GUI held up ..." lines (ui_record's _LagWatch)
            LAG_WATCH.start()
        except Exception as e:
            debug("Lag watch not started: {}".format(e))

    def tick(self):
        try:
            MEMORY_WATCH.tick()
        except Exception as e:
            debug("Memory watch: {}".format(e))
        try:
            # the alerts and series: the guides looked through every
            # few hours (RULES, below)
            RULES.tick()
        except Exception as e:
            debug("Rules: {}".format(e))
        try:
            due = vavoo_store.due_timers(kind=vavoo_store.KIND_REMIND)
            records = vavoo_store.due_timers(kind=vavoo_store.KIND_RECORD)
        except Exception as e:
            debug("Reminders not read: {}".format(e))
            return
        for timer in due:
            self.fire(timer)
        for timer in records:
            self.record(timer)

    def record(self, timer):
        """A recording set in the guide: starts 2 minutes before its
        programme (vavoo_store.alarm_time()), also in standby and with
        the plugin closed, until its end plus the same margin."""
        stop_at = (timer.get("stop") or 0) + vavoo_store.RECORD_MARGIN
        if stop_at <= time.time():
            return
        channel = {"name": timer.get("name"), "url": timer.get("url"),
                   "country_name": timer.get("country") or None,
                   "country_code": timer.get("country_code") or None,
                   "logo": timer.get("logo") or ""}
        recorder = RECORDINGS.start(channel, timer.get("title"), stop_at,
                                    quiet=True)
        if not NOTIFICATION_AVAILABLE:
            return
        if recorder is None:
            quick_notify(_("Scheduled recording not started: {}").format(
                to_string(timer.get("title"))), 6)
        elif not _in_standby():
            quick_notify(recording_text(timer.get("title"), stop_at), 4)

    def fire(self, timer):
        if self.session is None or _in_standby():
            return
        text = u"{}\n{}".format(
            to_text(_("Starting now: {}")).format(to_text(timer.get("title"))),
            to_text(_("On {} - watch it?")).format(to_text(timer.get("name"))))

        def answered(answer=None):
            if answer:
                play_reminder(self.session, timer)

        try:
            from Tools.Notifications import AddNotificationWithCallback
            AddNotificationWithCallback(
                answered, MessageBox, to_string(text), MessageBox.TYPE_YESNO,
                timeout=self.ANSWER_SECONDS, default=False)
        except Exception as e:
            debug("Reminder window not shown: {}".format(e))
            try:
                self.session.openWithCallback(
                    answered, MessageBox, to_string(text),
                    MessageBox.TYPE_YESNO, timeout=self.ANSWER_SECONDS,
                    default=False)
            except Exception:
                pass


REMINDERS = _ReminderService()


# ---------------------------------------------------------------------
# The guide that works for you (the app's Rules / OnNowActivity):
# alerts and series turned into timers, "On now" by theme
# ---------------------------------------------------------------------
def guide_country_names(max_count=vavoo_rules.MAX_COUNTRIES):
    """[(name, code)]: the countries "On now" shows and the alerts look
    through - the favourites' and recently watched ones first, then the
    list's own when they are few (vavoo_rules.rank_countries())."""
    countries = []
    try:
        from . import vavoo_proxy
        proxy = vavoo_proxy.proxy
        if proxy is not None and proxy.initialized:
            countries = list(proxy.countries_list)
    except Exception as e:
        debug("Guide countries: no list ({})".format(e))
    return vavoo_rules.rank_countries(
        vUtils.load_favourites() or [], vUtils.load_recent() or [],
        vavoo_store.visible_countries(countries), vUtils.get_country_code,
        vavoo_store.is_country_locked, max_count)


def country_channels(name, code, locked=None):
    """A country's channels as the guide takes them ({name, url, logo,
    country_name, country_code, category, epg_id}), from the proxy in
    this process, sources grouped as the lists show them; locked(name,
    country, category) True leaves one out (the PIN)."""
    from . import vavoo_proxy
    proxy = vavoo_proxy.proxy
    if proxy is None or not proxy.initialized:
        return []
    out = []
    for row in proxy.channel_rows(name, cfg.group_sources.value) or ():
        if not isinstance(row, dict) or not row.get("url"):
            continue
        channel_name = to_text(row.get("name"))
        category = to_text(row.get("category"))
        if locked is not None and locked(channel_name, name, category):
            continue
        out.append({"name": channel_name, "url": row.get("url"),
                    "logo": row.get("logo") or "", "country_name": name,
                    "country_code": code, "category": category,
                    "epg_id": row.get("epg_id") or ""})
    return out


def channel_programmes(channel, start, stop):
    """The channel's programmes between start and stop (the guide
    downloaded when needed, the matcher): background threads only."""
    _status, programmes = vUtils.lookup_programmes(
        channel.get("name"), channel.get("country_code"), start, stop,
        channel_id=_epg_channel_id(channel.get("url")),
        epg_id=channel.get("epg_id") or None)
    return programmes or []


def rule_timer(action, channel, programme):
    """A timer a rule asks for (vavoo_store, as the guide sets one)."""
    kind = vavoo_store.KIND_RECORD if action == vavoo_store.KIND_RECORD \
        else vavoo_store.KIND_REMIND
    return vavoo_store.add_timer(
        kind, channel.get("url"), channel.get("name"), programme[2],
        programme[0], programme[1], channel.get("country_name"),
        channel.get("country_code"), channel.get("logo")) is not None


def rule_has_timer(channel, start):
    url = channel.get("url")
    return bool(vavoo_store.find_timer(url, start) or vavoo_store.find_timer(
        url, start, vavoo_store.KIND_RECORD))


class _RulesScan(object):
    """Looks through the guides for the alerts and series (the app's
    Rules.scan) every SCAN_EVERY (6 h) of uptime while there are rules,
    and at once after a rule is made (now()): ticked by the reminders
    service, so also with the plugin closed. One look at a time, thread
    "vv-rules", resting for the rest (vUtils._Breather); never while a
    stream plays or with little memory (it waits for the next tick) -
    a look asked for (now()) only waits for the memory."""

    FIRST_AFTER = 120          # s of uptime before the first look

    def __init__(self):
        self.last = None
        self.busy = False
        self.asked = False
        self.on_done = None

    def now(self, on_done=None):
        """A look as soon as possible (a rule made); on_done(count) on
        the GUI thread once it is over."""
        self.asked = True
        if on_done is not None:
            self.on_done = on_done
        self.tick()

    def tick(self):
        if self.busy:
            return
        up = vavoo_store.uptime()
        if not self.asked:
            if up < self.FIRST_AFTER or (
                    self.last is not None and
                    up - self.last < vavoo_rules.SCAN_EVERY):
                return
            if vUtils.stream_playing():
                return
        if not vavoo_store.load_rules():
            self.last = up
            self.asked = False
            return
        available = vUtils.read_meminfo().get("MemAvailable")
        if available is not None and available < vUtils.PRELOAD_MIN_FREE_KB:
            return
        if not vUtils.is_proxy_ready():
            return
        self.busy = True
        self.asked = False
        self.last = up
        on_done, self.on_done = self.on_done, None
        thread = threading.Thread(target=named(
            lambda: self._work(on_done), "vv-rules"))
        thread.daemon = True
        thread.start()

    def _work(self, on_done):
        count = 0
        try:
            count = self.scan()
        except Exception as e:
            print("[Rules] Guides not looked through: %r" % (e,))
        finally:
            self.busy = False
        if on_done is not None:
            reactor.callFromThread(on_done, count)

    def scan(self, now=None):
        """One look (blocking): the timers set. Also the tests'."""
        now = time.time() if now is None else now
        rules = vavoo_store.load_rules()
        if not rules:
            return 0
        done = vavoo_store.rules_done(now)
        breather = vUtils._Breather()
        countries = guide_country_names() if any(
            r["kind"] == vavoo_store.RULE_ALERT for r in rules) else []
        count = vavoo_rules.scan(
            rules, countries,
            lambda name, code: country_channels(
                name, code, vavoo_store.is_channel_locked),
            lambda channel: channel_programmes(
                channel, now, now + vavoo_rules.SCAN_AHEAD),
            rule_timer, rule_has_timer, done, now, breather.tick)
        vavoo_store.save_rules_done(done, now)
        if count:
            print("[Rules] {} timers set from the guides".format(count))
            REMINDERS.start()
        return count


RULES = _RulesScan()


def add_alert(session, text, record=False, on_done=None):
    """An alert for `text` (the search, Recordings' YELLOW): its timers
    are set at once (RULES.now()) and every few hours after."""
    rule = vavoo_store.add_rule(
        vavoo_store.RULE_ALERT, text,
        vavoo_store.KIND_RECORD if record else vavoo_store.KIND_REMIND)
    if rule is None:
        return None
    REMINDERS.start(session)

    def scanned(count):
        if NOTIFICATION_AVAILABLE:
            quick_notify(_("Alert \"{}\": {} programmes found").format(
                to_string(rule["text"]), count), 4)
        if on_done is not None:
            on_done()
    if NOTIFICATION_AVAILABLE:
        quick_notify(_("Alert set: {}").format(to_string(rule["text"])), 3)
    RULES.now(scanned)
    return rule


def ask_alert(session, text, on_done=None):
    """Remind me / Record for an alert on `text`."""
    text = u" ".join(to_text(text).split())
    if not text:
        return

    def chosen(key):
        if key in ("remind", "record"):
            add_alert(session, text, key == "record", on_done)
    open_action_menu(
        session, to_string(to_text(_("Alert for \"{}\"")).format(text)),
        [(_("Remind me of every programme with it"), "remind"),
         (_("Record every programme with it"), "record")], chosen)


def theme_name(theme):
    return {
        None: _("All"), vavoo_rules.SPORT: _("Sport"),
        vavoo_rules.MOVIES: _("Movies"), vavoo_rules.SERIES: _("Series"),
        vavoo_rules.NEWS: _("News"), vavoo_rules.KIDS: _("Kids"),
        vavoo_rules.DOCS: _("Documentaries")}.get(theme, _("All"))


# ---------------------------------------------- the remote in the browser
#
# vavoo_web serves the page and the lists; what needs the screens comes
# from here (vavoo_web.set_actions(), at each REMINDERS.start()). A
# request runs in the proxy's thread: anything that touches a screen or
# Enigma2's player goes to the GUI thread (reactor.callFromThread()).

def _open_player():
    player = ACTIVE.get("player")
    if player is not None and not getattr(player, "_closed", True):
        return player
    return None


def web_playing():
    """{"name", "url", "where"} of what the plugin plays, or None."""
    player = _open_player()
    if player is not None:
        return {"name": to_text(getattr(player, "name", u"")),
                "url": to_text(getattr(player, "url", u"")),
                "where": "player"}
    channel = NOW_PLAYING.channel
    if NOW_PLAYING.owner == NOW_PLAYING.PREVIEW and channel:
        return {"name": to_text(channel.get("name")),
                "url": to_text(channel.get("url")), "where": "preview"}
    return None


def web_play(channel):
    """The phone's "play on the TV": a reminder's "watch it" (the
    player zaps, else the main list plays it, else the plugin opens)."""
    def go():
        session = REMINDERS.session
        if session is None:
            return
        play_reminder(session, {
            "name": channel.get("name"), "url": channel.get("url"),
            "country": channel.get("country_name"),
            "country_code": channel.get("country_code"),
            "logo": channel.get("logo")})
    reactor.callFromThread(go)
    return True


def web_stop():
    """Stop: the player closes (it hands the stream back to the list's
    window, as EXIT does), else the window's stream stops."""
    if _open_player() is None and web_playing() is None:
        return False

    def go():
        player = _open_player()
        if player is not None:
            player.cancel()
        elif REMINDERS.session is not None:
            NOW_PLAYING.preview_halt(REMINDERS.session)
    reactor.callFromThread(go)
    return True


def web_zap(step):
    if _open_player() is None:
        return False

    def go():
        player = _open_player()
        if player is not None:
            if step > 0:
                player.nextitem()
            else:
                player.previousitem()
    reactor.callFromThread(go)
    return True


def web_on_now(theme=None):
    """On now for the remote: the guides in memory only."""
    out = []
    missing = []
    themes = {}
    for name, code in guide_country_names():
        if vUtils.peek_epg_guide(code) is None:
            missing.append(to_text(name))
            continue
        for rows in on_now_rows(name, code, loaded_only=True):
            for channel, programme, row_theme in rows:
                themes[row_theme] = themes.get(row_theme, 0) + 1
                if theme and row_theme != theme:
                    continue
                item = vavoo_web.channel_json(
                    channel["name"], channel["url"], channel["country_name"],
                    channel["country_code"], channel.get("logo"),
                    channel.get("category"), None, now=False)
                item["now"] = {"title": to_text(programme[2]),
                               "start": int(programme[0]),
                               "stop": int(programme[1])}
                item["theme"] = row_theme or u""
                out.append(item)
    return {"channels": out, "missing": missing,
            "themes": dict((k or u"", v) for k, v in themes.items())}


def _recording_locked(name, country):
    if vavoo_store.is_channel_locked(name, country or None):
        return True
    return not country and bool(vavoo_store.locked_countries()) and \
        vavoo_store.has_pin()


def web_recordings():
    """Alerts, timers and recordings, none that needs the PIN."""
    rules = [{"id": r["id"], "text": to_text(rule_text(r)),
              "record": r.get("action") == vavoo_store.KIND_RECORD}
             for r in vavoo_store.load_rules()
             if not vavoo_store.is_channel_locked(r.get("name"),
                                                  r.get("country") or None)]
    timers = [{"id": t["id"], "title": to_text(t.get("title")),
               "name": to_text(t.get("name")), "start": int(t["start"]),
               "record": t["kind"] == vavoo_store.KIND_RECORD}
              for t in vavoo_store.load_timers()
              if not vavoo_store.is_channel_locked(
                  t.get("name"), t.get("country") or None)]
    running = dict((r.path, r) for r in RECORDINGS.running())
    recordings = []
    for rec in vavoo_record.list_recordings(recordings_folder(),
                                            list(running)):
        if _recording_locked(rec.get("name"), rec.get("country")):
            continue
        recorder = running.get(rec["path"])
        seconds = recorder.duration if recorder is not None else \
            rec.get("duration") or 0
        recordings.append({
            "id": to_text(os.path.basename(rec["path"])),
            "title": to_text(rec.get("title")),
            "name": to_text(rec.get("name")),
            "start": int(rec.get("start") or 0),
            "minutes": int(seconds // 60), "running": recorder is not None})
    return {"rules": rules, "timers": timers, "recordings": recordings}


def web_delete_recording(name):
    """A finished recording, by its file name in the recordings folder
    (never a path from the phone)."""
    running = set(r.path for r in RECORDINGS.running())
    for rec in vavoo_record.list_recordings(recordings_folder(),
                                            list(running)):
        if to_text(os.path.basename(rec["path"])) != to_text(name):
            continue
        if rec["path"] in running or _recording_locked(
                rec.get("name"), rec.get("country")):
            return False
        vavoo_record.delete_recording(rec["path"])
        print(u"[Remote] deleted %s" % to_text(name))
        return True
    return False


def web_alert(text, record):
    def go():
        if REMINDERS.session is not None:
            add_alert(REMINDERS.session, text, record)
    reactor.callFromThread(go)
    return True


def register_web_remote():
    vavoo_web.set_actions(
        enabled=lambda: bool(cfg.web_remote.value),
        grouped=lambda: bool(cfg.group_sources.value),
        standby=_in_standby, playing=web_playing, play=web_play,
        stop=web_stop, zap=web_zap, on_now=web_on_now,
        recordings=web_recordings, delete_recording=web_delete_recording,
        alert=web_alert, theme=current_theme)


def on_now_rows(name, code, stopped=None, batch=40, loaded_only=False):
    """A country's channels with what is on now: lists of (channel,
    programme, theme), `batch` at a time (blocking: the guide, the
    matcher - background threads only). No locked channel (the PIN) nor
    adult programme; loaded_only: nothing unless the country's guide is
    in memory already (the remote never starts a download)."""
    rows = []
    try:
        if loaded_only and vUtils.peek_epg_guide(code) is None:
            return
        locked = vavoo_store.is_channel_locked if loaded_only else \
            vavoo_store.needs_pin_for_channel
        channels = country_channels(name, code, locked)
        breather = vUtils._Breather()
        now = time.time()
        for number, channel in enumerate(channels):
            breather.tick()
            if stopped is not None and stopped():
                return
            if rows and number % batch == 0:
                yield rows
                rows = []
            status, current, _following = vUtils.lookup_now_next(
                channel["name"], code,
                channel_id=_epg_channel_id(channel["url"]))
            if status == "no_guide":
                break
            if current is None or not to_text(current[2]).strip() or \
                    not current[0] <= now < current[1]:
                continue
            category = vUtils.programme_category(current)
            if vavoo_rules.is_adult(category):
                continue
            rows.append((channel, current, vavoo_rules.theme_of(
                category, channel["name"], channel.get("category"))))
    except Exception as e:
        print(u"[OnNow] %s: %r" % (to_text(name), e))
    if rows:
        yield rows


class VavooOnNow(VavooPickScreen):
    """On now (the app's OnNowActivity): what every channel of your
    countries shows now (guide_country_names(): 3 at most, each guide
    in memory), by theme - from the guide's categories, else the
    channel (vavoo_rules.theme_of()). LEFT / RIGHT the theme, GREEN
    the theme by a menu (with counts), YELLOW the country, OK plays the
    channel (the list shown as the player's), INFO / EPG the guide of
    the channels shown. The guides load in thread "vv-onnow", the list
    growing country by country."""

    THEMES = (None,) + vavoo_rules.THEMES
    REFRESH_MS = 60000
    last_theme = None          # (kept while Enigma2 runs, as the app's)

    def __init__(self, session):
        self._closed = False
        self.theme = VavooOnNow.last_theme
        self.country = None
        self.countries = guide_country_names()
        self._all = []         # (channel, programme, theme)
        self._shown = []
        self._loading = True
        self._selected_url = None
        VavooPickScreen.__init__(
            self, session, _("What your countries' channels show now."),
            (_("Back"), _("Theme"), _("Country"), ""))
        self._timer = eTimer()
        self._timer_conn = timer_connect(self._timer, self.refresh)
        self.onLayoutFinish.append(self._load)
        self.onClose.append(self._on_close)

    def _on_close(self):
        self._closed = True
        self._timer.stop()

    def key_actions(self):
        return {"ok": self.ok, "green": self.choose_theme,
                "yellow": self.choose_country,
                "left": lambda: self.step_theme(-1),
                "right": lambda: self.step_theme(1),
                "info": self.open_guide, "epg": self.open_guide}

    def direct_keys(self):
        return {"play": self.ok}

    def help_rows(self):
        return [
            ("OK / PLAY", _("Watch the channel")),
            (_("LEFT / RIGHT"), _("Previous / next theme")),
            (_("GREEN"), _("Choose the theme")),
            (_("YELLOW"), _("Choose the country")),
            ("INFO / EPG", _("Programme guide")),
            (_("RED / EXIT"), _("Back")),
        ]

    def _load(self):
        if self._closed:
            return
        if not self.countries:
            self._loading = False
            self.refresh()
            return
        self.refresh()
        countries = list(self.countries)

        def work():
            for name, code in countries:
                for rows in self._collect(name, code):
                    if self._closed:
                        return
                    reactor.callFromThread(self._add_rows, rows)
            if not self._closed:
                reactor.callFromThread(self._loaded)
        thread = threading.Thread(target=named(work, "vv-onnow"))
        thread.daemon = True
        thread.start()

    BATCH = 40

    def _collect(self, name, code):
        """One country's rows, a few at a time (blocking: the guide,
        the matcher - the first look at a channel is the slow one)."""
        for rows in on_now_rows(name, code, lambda: self._closed,
                                self.BATCH):
            yield rows

    def _add_rows(self, rows):
        if self._closed:
            return
        self._all = self._all + rows
        self.refresh()

    def _loaded(self):
        if self._closed:
            return
        self._loading = False
        self.refresh()

    def refresh(self, select=None):
        if self._closed:
            return
        now = time.time()
        self._shown = [
            r for r in self._all
            if (self.theme is None or r[2] == self.theme) and
            (self.country is None or r[0]["country_name"] == self.country)
            and r[1][1] > now]
        rows = []
        for channel, programme, _theme in self._shown:
            left = max(1, int((programme[1] - now) // 60))
            rows.append(show_list(
                channel["name"], channel["url"], is_channel=True,
                logo_url=channel.get("logo"), kind="big",
                themed=self._themed, value=to_string(to_text(
                    _("{} min left")).format(left)),
                display=to_string(u"{}  ·  {}".format(
                    to_text(programme[2]), to_text(channel["name"])))))
        index = 0
        for i, (channel, _p, _t) in enumerate(self._shown):
            if channel["url"] == self._selected_url:
                index = i
                break
        self._show(rows, index if select is None else select)
        if not self.countries:
            status = _("Add favourites (or watch some channels) to see "
                       "what is on in their countries.")
        else:
            names = [self.country] if self.country else \
                [c[0] for c in self.countries]
            status = to_text(_("{}  ·  {} programmes in {}")).format(
                to_text(theme_name(self.theme)), len(self._shown),
                u", ".join(to_text(n) for n in names))
            if self._loading:
                status += u"  ·  " + to_text(_("Loading the guides..."))
            elif not self._shown:
                status += u"  ·  " + to_text(_("Nothing found"))
        self['statusbar'].setText(to_string(status))
        self._describe()
        self._timer.start(self.REFRESH_MS, True)

    def _selected(self):
        index = self._index()
        if 0 <= index < len(self._shown):
            return self._shown[index]
        return None

    def _describe(self):
        row = self._selected()
        if row is None:
            self['description'].setText(
                _("What your countries' channels show now."))
            return
        channel, programme, _theme = row
        self._selected_url = channel["url"]
        text = u"{} – {}  {}".format(
            to_text(clock_text(programme[0])),
            to_text(clock_text(programme[1])), to_text(programme[2]))
        category = vavoo_rules.first_category(
            vUtils.programme_category(programme))
        if category:
            text += u"  ({})".format(category)
        if programme[3]:
            text += u"\n" + to_text(programme[3])
        self['description'].setText(to_string(text))

    def move_up(self):
        VavooPickScreen.move_up(self)
        self._describe()

    def move_down(self):
        VavooPickScreen.move_down(self)
        self._describe()

    def page_up(self):
        VavooPickScreen.page_up(self)
        self._describe()

    def page_down(self):
        VavooPickScreen.page_down(self)
        self._describe()

    def _set_theme(self, theme):
        self.theme = VavooOnNow.last_theme = theme
        self.refresh(0)

    def step_theme(self, direction):
        i = self.THEMES.index(self.theme) if self.theme in self.THEMES else 0
        self._set_theme(self.THEMES[(i + direction) % len(self.THEMES)])
        if NOTIFICATION_AVAILABLE:
            quick_notify(theme_name(self.theme), 1)

    def choose_theme(self):
        counts = {}
        for channel, _p, theme in self._all:
            if self.country is None or channel["country_name"] == self.country:
                counts[theme] = counts.get(theme, 0) + 1
        entries = []
        for theme in self.THEMES:
            n = sum(counts.values()) if theme is None else counts.get(theme, 0)
            label = u"{} ({})".format(to_text(theme_name(theme)), n)
            if theme == self.theme:
                label += u"  ✓"
            entries.append((to_string(label), theme or "all"))
        open_action_menu(
            self.session, _("Theme"), entries,
            lambda key: self._set_theme(None if key == "all" else key)
            if not self._closed else None)

    def choose_country(self):
        if len(self.countries) < 2:
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("The countries of your favourites and of the "
                               "channels you watch are shown here."), 4)
            return
        entries = [(to_string(to_text(_("All")) + (
            u"  ✓" if self.country is None else u"")), "")]
        for name, _code in self.countries:
            entries.append((to_string(to_text(name) + (
                u"  ✓" if name == self.country else u"")), to_string(name)))

        def chosen(key):
            if self._closed or key is None:
                return
            self.country = None
            for name, _code in self.countries:
                if to_string(name) == key:
                    self.country = name
            self.refresh(0)
        open_action_menu(self.session, _("Country"), entries, chosen)

    def _channels(self):
        return [r[0] for r in self._shown]

    def ok(self):
        if self._selected() is None:
            return
        from .plugin import play_entries     # (plugin.py imports this module)
        play_entries(self.session, self, self._channels(), self._index())

    def open_guide(self):
        if self._selected() is None:
            return

        def closed(result=None):
            if self._closed or not result or result[0] != "watch":
                return
            from .plugin import play_entries
            play_entries(self.session, self, self._channels(), result[1])
        self.session.openWithCallback(
            closed, VavooGuide, self._channels(), self._index(),
            _("On now"))


# ---------------------------------------------------------------------
# The programme guide grid (the app's EpgGuideActivity / EpgGrid)
# ---------------------------------------------------------------------
GUIDE_STEP = 1800          # the window moves by half hours
GUIDE_BACK = 3 * 3600      # and reaches this far back
GUIDE_SETTLE_MS = 300
GUIDE_REFRESH_MS = 60000


class GuideList(MenuList):
    """A MultiContent list whose rows VavooGuide draws whole (the time
    ruler, the grid): one font, a fixed row height, no selection."""

    def __init__(self, item_height, font_name, font_size):
        MenuList.__init__(self, [], False, eListboxPythonMultiContent)
        self.item_height = item_height
        self.l.setItemHeight(item_height)
        self.l.setFont(0, gFont(font_name, font_size))


class VavooGuide(Screen):
    """The programme guide (the app's EpgGuideActivity): the channels
    of the list it was opened from down, three hours across, a box per
    programme. Closes with ("watch", index) when a channel is to be
    watched, else None.

    `channels`: [{"name", "url", "country_name", "country_code",
    "logo", "category", "epg_id"}]. `over_player`: drawn over the
    video (MENU closes it, CH± zaps the player through on_zap(delta),
    which returns the index now playing)."""

    _closed = True          # (ui_base's CLOSED_UNTIL_OPEN)

    def __init__(self, session, channels, start_index=0, title="",
                 over_player=False, on_zap=None):
        self._closed = False
        self.session = session
        Screen.__init__(self, session)
        self.channels = list(channels)
        self.title_text = to_text(title)
        self.over = over_player
        self.on_zap = on_zap
        preview = bool(cfg.preview_window.value) and not over_player
        skin = build_theme_skin("guide", preview=preview, over=over_player)
        self._themed = skin is not None
        self.skin = skin or vavoo_theme.guide_classic(
            THEME_WIDTH, large_text(), preview, over_player)
        self.m = vavoo_theme.guide_metrics(large_text(), THEME_WIDTH,
                                           preview)
        colors = vavoo_theme.guide_colors(
            current_theme() if self._themed else "classic")
        self.colors = dict((key, vavoo_theme.e2_int(value))
                           for key, value in colors.items()
                           if key not in ("font", "font_bold"))
        self.rows = max(1, min(self.m["rows"], len(self.channels)))
        self['heading'] = Label("")
        self['details'] = Label("")
        self['ruler'] = GuideList(self.m["header_h"], colors["font"],
                                  max(8, int(self.m["header_h"] * 0.42)))
        self['grid'] = GuideList(self.m["row_h"], colors["font"],
                                 self.m["font_size"])
        # RED records the highlighted programme (its caption follows it:
        # _update_record_key()); EXIT / BACK close
        self['red'] = Label(to_string(u"\u25cf " + to_text(_("Record"))))
        self['green'] = Label(_("Watch"))
        self['yellow'] = Label(to_string(u"◀ " + to_text(_("Earlier"))))
        self['blue'] = Label(to_string(to_text(_("Later")) + u" ▶"))

        now = time.time()
        self.min_start = floor_half_hour(now - GUIDE_BACK)
        self.max_start = max(self.min_start, floor_half_hour(
            now + vUtils._EPG_GUIDE_AHEAD - vavoo_theme.GUIDE_WINDOW))
        self.win_start = floor_half_hour(now)
        self.focus = now
        self.sel_row = max(0, min(int(start_index or 0),
                                  len(self.channels) - 1))
        self.first_row = max(0, min(self.sel_row - self.rows // 2,
                                    len(self.channels) - self.rows))
        # url -> (status, programmes); status "ok", "no_match",
        # "no_programme", "no_guide", "no_country"
        self.data = {}
        self._digits = ""
        self._digit_time = 0
        self._lock = threading.Lock()
        self._wanted = []
        self._working = False
        self._settle_timer = eTimer()
        self._refresh_timer = eTimer()
        self._timer_conns = [
            timer_connect(timer, fn)
            for timer, fn in ((self._settle_timer, self._load_visible),
                              (self._refresh_timer, self._refresh))]

        actions = {
            "ok": self.ok, "cancel": self.close_guide,
            "red": self.record_selected, "green": self.watch,
            "yellow": lambda: self.shift(-3600),
            "blue": lambda: self.shift(3600),
            "up": lambda: self.move_row(-1, wrap=True),
            "down": lambda: self.move_row(1, wrap=True),
            "left": self.previous_programme,
            "right": self.next_programme,
            "nextBouquet": lambda: self.page(-1),
            "prevBouquet": lambda: self.page(1),
            "menu": self.menu, "info": self.go_now, "epg": self.go_now,
        }
        for digit in range(10):
            actions[str(digit)] = (lambda d: lambda: self.number(d))(digit)
        self['actions'] = ActionMap(
            ['OkCancelActions', 'ColorActions', 'DirectionActions',
             'MenuActions', 'InfobarEPGActions', 'NumberActions'],
            actions, -1)
        self['epg_keys'] = info_page_keys(actions)
        # The direct keys (keymap.xml): REC the highlighted programme,
        # PLAY watch it, PVR the recordings (not over the player), HELP
        keys = {"record": self.record_selected, "play": self.watch,
                "help": self.show_help, "back": self.close_guide}
        if not over_player:
            keys["recordings"] = lambda: self.session.open(VavooRecordings)
        self['list_keys'] = list_keys(keys)
        self.onLayoutFinish.append(self._start)
        self.onClose.append(self._mark_closed)

    def record_selected(self):
        """REC: record the highlighted programme (on now: from now; to
        come: a timer) - again: cancel / stop. As OK -> Record."""
        if not self.channels or not 0 <= self.sel_row < len(self.channels):
            return
        programme = self._selected_programme()
        if programme is None or programme[1] <= time.time():
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("No programme to record here"), 2)
            return
        self.toggle_record(self.channels[self.sel_row], programme)

    def help_rows(self):
        rows = [
            ("OK", _("A programme to come: remind / record / record "
                     "every episode / watch")),
            (_("RED / REC"), _("Record the programme (again: cancel / stop)")),
            (_("GREEN / PLAY"), _("Watch the channel")),
            (_("UP / DOWN"), _("Channel")),
            (_("LEFT / RIGHT"), _("Programme")),
            (_("YELLOW / BLUE"), _("An hour back / on")),
            ("INFO / EPG", _("Now")),
            ("MENU", _("Now, the programme's actions")),
            ("CH+ / CH-", _("Page up / down")),
            ("1-9", _("Go to that channel")),
            (_("EXIT / BACK"), _("Close")),
        ]
        if not self.over:
            rows.insert(9, (_("PVR / FILE"), _("Recordings")))
        return rows

    def show_help(self):
        show_keys(self.session, self.help_rows())

    # ---- state

    def _mark_closed(self):
        self._closed = True
        for timer in (self._settle_timer, self._refresh_timer):
            try:
                timer.stop()
            except Exception:
                pass
        with self._lock:
            self._wanted = []

    def _start(self):
        self._load_visible()
        self.draw()
        self._refresh_timer.start(GUIDE_REFRESH_MS, True)

    def _refresh(self):
        """Once a minute: the now line moves."""
        if self._closed:
            return
        self.draw()
        self._refresh_timer.start(GUIDE_REFRESH_MS, True)

    def _range(self):
        return self.min_start, self.max_start + vavoo_theme.GUIDE_WINDOW

    def _visible(self):
        return range(self.first_row,
                     min(len(self.channels), self.first_row + self.rows))

    def _locked(self, channel):
        try:
            return vavoo_store.needs_pin_for_channel(
                channel.get("name"), channel.get("country_name"),
                channel.get("category"))
        except Exception:
            return False

    def _status(self, index):
        """("locked" | "loading" | status word, programmes)."""
        channel = self.channels[index]
        if self._locked(channel):
            return "locked", []
        answer = self.data.get(channel.get("url"))
        if answer is None:
            return "loading", []
        return answer

    def _programmes(self, index):
        status, programmes = self._status(index)
        return programmes if status == "ok" else []

    # ---- loading (the visible rows only; the latest page wins)

    def _load_visible(self):
        if self._closed:
            return
        start, stop = self._range()
        wanted = []
        rows = sorted(self._visible(), key=lambda i: abs(i - self.sel_row))
        for index in rows:
            channel = self.channels[index]
            url = channel.get("url")
            if url in self.data or self._locked(channel):
                continue
            try:
                answer = vUtils.peek_programmes(
                    channel.get("name"), channel.get("country_code"),
                    start, stop)
            except Exception:
                answer = None
            if answer is not None:
                self.data[url] = answer
            else:
                wanted.append(index)
        if not wanted:
            return
        with self._lock:
            self._wanted = wanted
            start_worker = not self._working
            if start_worker:
                self._working = True
        if start_worker:
            worker = threading.Thread(target=named(self._work, "vv-guide"))
            worker.daemon = True
            worker.start()
        self._draw_heading()

    def _work(self):
        # (what it needs kept here: the screen's attributes are gone
        # once it has closed - CLOSED_UNTIL_OPEN)
        if self._closed:
            return
        start, stop = self._range()
        lock, channels = self._lock, self.channels
        while True:
            with lock:
                if self._closed:
                    return
                if not self._wanted:
                    self._working = False
                    break
                index = self._wanted.pop(0)
            channel = channels[index]
            try:
                answer = vUtils.lookup_programmes(
                    channel.get("name"), channel.get("country_code"),
                    start, stop, channel_id=_epg_channel_id(
                        channel.get("url")),
                    epg_id=channel.get("epg_id"))
            except Exception as e:
                debug("Guide: lookup failed: {}".format(e))
                answer = ("no_guide", [])
            if not self._closed:
                reactor.callFromThread(self._arrived, channel.get("url"),
                                       answer)
        if not self._closed:
            reactor.callFromThread(self._draw_heading)

    def _arrived(self, url, answer):
        if self._closed:
            return
        self.data[url] = answer
        if any(self.channels[i].get("url") == url for i in self._visible()):
            self.draw()

    # ---- drawing

    def _x(self, timestamp):
        return int(self.m["name_w"] + (timestamp - self.win_start) *
                   self.m["time_w"] / float(vavoo_theme.GUIDE_WINDOW))

    def _rect(self, x, y, w, h, color):
        return MultiContentEntryText(
            pos=(int(x), int(y)), size=(max(1, int(w)), max(1, int(h))),
            font=0, text="", backcolor=color, backcolor_sel=color)

    def _text(self, x, y, w, h, text, color, halign=RT_HALIGN_LEFT):
        return MultiContentEntryText(
            pos=(int(x), int(y)), size=(max(1, int(w)), max(1, int(h))),
            font=0, text=to_string(text), flags=halign | RT_VALIGN_CENTER,
            color=color, color_sel=color)

    def draw(self):
        if self._closed:
            return
        self['ruler'].l.setList([self._ruler_entry()])
        self['grid'].l.setList([self._row_entry(i) for i in self._visible()])
        self._draw_heading()
        self._draw_details()
        self._update_record_key()

    def _update_record_key(self):
        """RED's caption for the highlighted programme: what pressing it
        would do (record_selected() / toggle_record())."""
        text = u"\u25cf " + to_text(_("Record"))
        try:
            programme = self._selected_programme()
            if programme is not None and programme[1] > time.time() and \
                    0 <= self.sel_row < len(self.channels):
                channel = self.channels[self.sel_row]
                if vavoo_store.find_timer(channel.get("url"), programme[0],
                                          vavoo_store.KIND_RECORD):
                    text = to_text(_("Cancel recording"))
                elif self._recording_now(channel, programme):
                    text = to_text(_("Stop recording"))
        except Exception as e:
            debug("Guide: record key not updated: {}".format(e))
        self['red'].setText(to_string(text))

    def _draw_heading(self):
        if self._closed:
            return
        text = self.title_text
        with self._lock:
            loading = self._working
        if loading:
            text += u"  ·  " + to_text(_("Loading…"))
        self['heading'].setText(to_string(text))

    def _ruler_entry(self):
        """The time ruler: a half-hour label and tick every half hour,
        the now line with its dot (EpgGrid's header)."""
        m, c = self.m, self.colors
        height = m["header_h"]
        half = m["time_w"] / 6.0
        entry = [(None,), self._rect(0, 0, m["grid_w"], height,
                                     c["grid_header"])]
        tick_top = int(height * 0.75)
        for step in range(6):
            moment = self.win_start + step * GUIDE_STEP
            x = m["name_w"] + step * half
            local = time.localtime(moment)
            label = to_text(clock_text(moment))
            if local.tm_hour == 0 and local.tm_min == 0:
                label = to_text(time.strftime("%a ", local)) + label
            entry.append(self._text(x + m["pad"], 0, half - m["pad"],
                                    tick_top, label, c["tick_text"]))
            entry.append(self._rect(x, tick_top, 2, height - tick_top,
                                    c["tick_line"]))
        x_now = self._x(time.time())
        if m["name_w"] <= x_now < m["grid_w"]:
            entry.append(self._rect(x_now - 1, 0, 3, height,
                                    c["grid_now_line"]))
            dot = max(4, int(height * 0.18))
            entry.append(self._rect(x_now - dot // 2, height - dot, dot,
                                    dot, c["grid_now_line"]))
        return entry

    def _row_entry(self, index):
        m, c = self.m, self.colors
        channel = self.channels[index]
        height, width = m["row_h"], m["grid_w"]
        name_w, pad = m["name_w"], m["pad"]
        selected = index == self.sel_row
        now = time.time()
        entry = [(index,)]
        x_now = self._x(now)
        if name_w <= x_now < width:
            # the now line, behind the boxes (seen in their gaps)
            entry.append(self._rect(x_now - 1, 0, 3, height,
                                    c["grid_now_line"]))
        digits = len(str(len(self.channels)))
        entry.append(self._rect(2, 2, name_w - 4, height - 4,
                                c["selected"] if selected else c["grid_name"]))
        entry.append(self._text(
            2 + pad, 0, name_w - 4 - 2 * pad, height,
            u"{}  {}".format(row_number(index + 1, digits, u" "),
                             to_text(channel.get("name"))), 0xffffff))
        status, programmes = self._status(index)
        win_end = self.win_start + vavoo_theme.GUIDE_WINDOW
        shown = [p for p in programmes
                 if p[1] > self.win_start and p[0] < win_end]
        if not shown:
            entry.append(self._rect(name_w + 2, 2, width - name_w - 4,
                                    height - 4, c["none"]))
            if status == "locked":
                lock_h = max(8, int(height * 0.5))
                lock = vavoo_store.lock_path(lock_h)
                png = scaled_icon(lock, int(lock_h * 0.75), lock_h) \
                    if lock else None
                if png is not None:
                    entry.append(MultiContentEntryPixmapAlphaBlend(
                        pos=(name_w + 2 + pad, (height - lock_h) // 2),
                        size=(int(lock_h * 0.75), lock_h), png=png))
            else:
                entry.append(self._text(
                    name_w + 2 + pad, 0, width - name_w - 4 - 2 * pad, height,
                    _("Loading…") if status == "loading"
                    else _("No programme information"), c["no_info"]))
            return entry
        chosen = self._selected_programme() if selected else None
        recording = RECORDINGS.recording_of(channel.get("url")) is not None
        for programme in shown:
            x0 = max(name_w, self._x(programme[0])) + 2
            x1 = min(width, self._x(programme[1])) - 2
            if x1 <= x0:
                continue
            if chosen is not None and programme == chosen:
                color, text_color = c["selected"], 0xffffff
            elif programme[0] <= now < programme[1]:
                color, text_color = c["grid_now"], c["text"]
            else:
                color, text_color = c["grid_prog"], c["text"]
            entry.append(self._rect(x0, 2, x1 - x0, height - 4, color))
            if x1 - x0 - 2 * pad <= height * 0.5:
                continue
            left = x0 + pad
            if vavoo_store.find_timer(channel.get("url"), programme[0]):
                # a reminder is set: the app's ⏰ before the title
                side = max(8, int(height * 0.4))
                mark = vavoo_store.clock_path(side)
                png = scaled_icon(mark, side, side) if mark else None
                if png is not None:
                    entry.append(MultiContentEntryPixmapAlphaBlend(
                        pos=(left, (height - side) // 2), size=(side, side),
                        png=png))
                    left += side + pad // 2
            title = programme[2]
            if vavoo_store.find_timer(channel.get("url"), programme[0],
                                      vavoo_store.KIND_RECORD) or (
                    recording and programme[0] <= now < programme[1]):
                # a recording set (or running): the app's "● "
                title = u"● " + to_text(title)
            entry.append(self._text(left, 0, x1 - pad - left, height,
                                    title, text_color))
        return entry

    def _draw_details(self):
        if not self.channels:
            return
        channel = self.channels[self.sel_row]
        name = to_text(channel.get("name"))
        status, _programmes = self._status(self.sel_row)
        programme = self._selected_programme()
        if programme is None:
            text = u"{}\n{}".format(name, to_text(
                _("Loading…") if status == "loading"
                else _("No programme information")))
        else:
            text = u"{}  ·  {}–{}  {}".format(
                name, to_text(programme_time(programme[0])),
                to_text(clock_text(programme[1])), to_text(programme[2]))
            if programme[3]:
                text += u"\n" + to_text(programme[3])
        self['details'].setText(to_string(text))

    # ---- selection and the window (EpgGrid's rules)

    def _selected_programme(self):
        """The programme at the focus time, else the first after it,
        else the last."""
        programmes = self._programmes(self.sel_row)
        if not programmes:
            return None
        for programme in programmes:
            if programme[0] <= self.focus < programme[1]:
                return programme
        for programme in programmes:
            if programme[0] > self.focus:
                return programme
        return programmes[-1]

    def _clamp_start(self, start):
        return max(self.min_start, min(start, self.max_start))

    def focus_on(self, moment):
        last = self.max_start + vavoo_theme.GUIDE_WINDOW - 1
        moment = max(self.min_start, min(moment, last))
        if moment < self.win_start:
            self.win_start = self._clamp_start(floor_half_hour(moment))
        elif moment >= self.win_start + vavoo_theme.GUIDE_WINDOW:
            self.win_start = self._clamp_start(
                floor_half_hour(moment) - vavoo_theme.GUIDE_WINDOW +
                GUIDE_STEP)
        self.focus = moment

    def shift(self, delta):
        """The window `delta` seconds on (it stops at its limits; the
        focus stays inside it)."""
        start = self._clamp_start(self.win_start + delta)
        self.focus = max(start, min(self.focus + delta,
                                    start + vavoo_theme.GUIDE_WINDOW - 1))
        self.win_start = start
        self.draw()

    def go_now(self):
        now = time.time()
        self.win_start = self._clamp_start(floor_half_hour(now))
        self.focus = now
        self.draw()

    def previous_programme(self):
        self._step_programme(-1)

    def next_programme(self):
        self._step_programme(1)

    def _step_programme(self, direction):
        programmes = self._programmes(self.sel_row)
        chosen = self._selected_programme()
        if chosen is not None:
            index = programmes.index(chosen) + direction
            if 0 <= index < len(programmes):
                self.focus_on(max(programmes[index][0], self.min_start) + 1)
                self.draw()
                return
        self.shift(direction * GUIDE_STEP)

    def _show_row(self):
        first = self.first_row
        if self.sel_row < self.first_row:
            self.first_row = self.sel_row
        elif self.sel_row >= self.first_row + self.rows:
            self.first_row = self.sel_row - self.rows + 1
        if first != self.first_row:
            self._settle_timer.start(GUIDE_SETTLE_MS, True)

    def select_row(self, index):
        if not self.channels:
            return
        self.sel_row = max(0, min(index, len(self.channels) - 1))
        self._show_row()
        self.draw()

    def move_row(self, delta, wrap=False):
        if not self.channels:
            return
        index = self.sel_row + delta
        if wrap:
            index %= len(self.channels)
        self.select_row(index)

    def page(self, direction):
        """CH± / PAGE: a page of channels - over the player, CH± zaps
        the player and the grid follows."""
        if self.over and self.on_zap is not None:
            try:
                index = self.on_zap(direction)
            except Exception as e:
                debug("Guide: zap failed: {}".format(e))
                return
            if index is not None:
                self.select_row(int(index))
            return
        self.select_row(self.sel_row + direction * self.rows)

    def number(self, digit):
        """Typed within 1.5 s the digits add up (1, 2 = channel 12); a
        0 on its own goes back to now."""
        now = time.time()
        if now - self._digit_time > 1.5:
            self._digits = ""
        self._digit_time = now
        if not self._digits and digit == 0:
            self.go_now()
            return
        self._digits = (self._digits + str(digit))[-4:]
        target = int(self._digits) - 1
        if 0 <= target < len(self.channels):
            self.select_row(target)

    # ---- actions

    def ok(self):
        """A programme still to come: Remind me / Record / Watch (the
        app's programmeMenu); one on now, or none: watch the channel."""
        programme = self._selected_programme()
        if programme is None or programme[0] <= time.time():
            self.watch()
            return
        channel = self.channels[self.sel_row]
        entries = self._programme_actions(channel, programme) + \
            [(_("Watch"), "watch")]
        open_action_menu(
            self.session, to_string(programme[2]), entries,
            lambda key: self._on_action(key, channel, programme))

    def _programme_actions(self, channel, programme):
        """What can be done with a programme not over yet (the app's
        programmeActions): its reminder (one still to come), its
        recording."""
        now = time.time()
        url = channel.get("url")
        out = []
        reminder = vavoo_store.find_timer(url, programme[0])
        if programme[0] > now or reminder:
            out.append((_("Cancel reminder") if reminder else _("Remind me"),
                        "remind"))
        if programme[1] > now:
            if vavoo_store.find_timer(url, programme[0],
                                      vavoo_store.KIND_RECORD):
                out.append((_("Cancel recording"), "record"))
            elif self._recording_now(channel, programme):
                out.append((_("Stop recording"), "record"))
            else:
                out.append((_("Record"), "record"))
        if programme[1] > now and to_text(programme[2]).strip():
            # (the app's "Record every episode": a series rule)
            out.append((_("Stop recording every episode")
                        if vavoo_store.series_rule(url, programme[2])
                        else _("Record every episode"), "series"))
        return out

    def _recording_now(self, channel, programme):
        now = time.time()
        return programme[0] <= now < programme[1] and \
            RECORDINGS.recording_of(channel.get("url")) is not None

    def _on_action(self, key, channel, programme):
        if self._closed or key is None:
            return
        if key in ("remind", "record", "series") and (channel is None or
                                                      programme is None):
            return
        if key == "watch":
            self.watch()
        elif key == "remind":
            self.toggle_reminder(channel, programme)
        elif key == "record":
            self.toggle_record(channel, programme)
        elif key == "series":
            self.toggle_series(channel, programme)
        elif key == "now":
            self.go_now()
        elif key == "settings":
            open_settings(self.session)

    def toggle_record(self, channel, programme):
        """Record / Cancel recording / Stop recording."""
        url = channel.get("url")
        timer = vavoo_store.find_timer(url, programme[0],
                                       vavoo_store.KIND_RECORD)
        if timer:
            vavoo_store.remove_timer(timer["id"])
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("Cancelled"), 2)
            self.draw()
            return
        if self._recording_now(channel, programme):
            RECORDINGS.recording_of(url).stop()
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("Recording stopped"), 2)
            self.draw()
            return
        if vavoo_store.needs_pin_for_channel(
                channel.get("name"), channel.get("country_name")):
            # (parental control: a locked channel only with the PIN)
            ask_pin(self.session, self,
                    lambda: self._record(channel, programme))
            return
        self._record(channel, programme)

    def _record(self, channel, programme):
        """One on now (or starting within the margin) is recorded at
        once, until its end plus 2 minutes; one still to come is set
        (vavoo_store timer "record", started by REMINDERS)."""
        now = time.time()
        if self._closed or programme[1] <= now:
            return
        if programme[0] - vavoo_store.RECORD_MARGIN <= now:
            stop_at = programme[1] + vavoo_store.RECORD_MARGIN
            if RECORDINGS.start(channel, programme[2], stop_at) is not None \
                    and NOTIFICATION_AVAILABLE:
                quick_notify(recording_text(programme[2], stop_at), 3)
        else:
            vavoo_store.add_timer(
                vavoo_store.KIND_RECORD, channel.get("url"),
                channel.get("name"), programme[2], programme[0],
                programme[1], channel.get("country_name"),
                channel.get("country_code"), channel.get("logo"))
            REMINDERS.start(self.session)
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("Recording set: {}").format(
                    to_string(programme[2])), 3)
        self.draw()

    def toggle_series(self, channel, programme):
        """Record every episode (a series rule: the same title on this
        channel, its timers set at once and every few hours after) /
        stop it (the timers already set stay)."""
        rule = vavoo_store.series_rule(channel.get("url"), programme[2])
        if rule is not None:
            vavoo_store.remove_rule(rule["id"])
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("Episodes no longer recorded: {}").format(
                    to_string(programme[2])), 3)
            self.draw()
            return

        def add():
            if self._closed:
                return
            if vavoo_store.add_rule(
                    vavoo_store.RULE_SERIES, programme[2],
                    vavoo_store.KIND_RECORD, channel.get("url"),
                    channel.get("name"), channel.get("country_name"),
                    channel.get("country_code"), channel.get("logo")) is None:
                return
            REMINDERS.start(self.session)
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("Every episode recorded: {}").format(
                    to_string(programme[2])), 3)
            RULES.now(lambda count: None if self._closed else self.draw())
        if vavoo_store.needs_pin_for_channel(
                channel.get("name"), channel.get("country_name")):
            ask_pin(self.session, self, add)
            return
        add()

    def toggle_reminder(self, channel, programme):
        existing = vavoo_store.find_timer(channel.get("url"), programme[0])
        if existing:
            vavoo_store.remove_timer(existing["id"])
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("Cancelled"), 2)
        else:
            vavoo_store.add_timer(
                vavoo_store.KIND_REMIND, channel.get("url"),
                channel.get("name"), programme[2], programme[0],
                programme[1], channel.get("country_name"),
                channel.get("country_code"), channel.get("logo"))
            REMINDERS.start(self.session)
            if NOTIFICATION_AVAILABLE:
                quick_notify(_("Reminder set: {}").format(
                    to_string(programme[2])), 3)
        self.draw()

    def watch(self):
        if self.channels:
            self.close(("watch", self.sel_row))

    def menu(self):
        """MENU: the app's key menu - Now, what can be done with the
        programme highlighted (not over yet: reminder, recording), and
        the settings (not over the player)."""
        channel = self.channels[self.sel_row] if self.channels else None
        programme = self._selected_programme() if channel else None
        entries = [(_("Now"), "now")]
        if programme is not None and programme[1] > time.time():
            entries += self._programme_actions(channel, programme)
        if not self.over:
            entries.append((_("Settings"), "settings"))
        open_action_menu(
            self.session, _("Options"), entries,
            lambda key: self._on_action(key, channel, programme))

    def close_guide(self):
        self.close(None)
