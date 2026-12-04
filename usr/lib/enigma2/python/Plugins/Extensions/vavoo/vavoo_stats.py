# -*- coding: utf-8 -*-
from __future__ import absolute_import, print_function

import hashlib
import threading
import time
import os
import random
import json

from enigma import eTimer

from . import __version__


try:
    from .vUtils import debug, error, timer_connect
except ImportError:
    def debug(*args):
        print("[Stats]", *args)

    def error(*args):
        print("[Stats ERROR]", *args)

    def timer_connect(timer, fn):
        # as vUtils' (DreamOS: keep the connection it returns)
        try:
            timer.callback.append(fn)
            return None
        except AttributeError:
            return timer.timeout.connect(fn)


# Config
# STATS_SERVER_URL = "https://eok6mh4569lds82.m.pipedream.net/"
STATS_SERVER_URL = "https://script.google.com/macros/s/AKfycbz2xuo6WrL9JpVK_YMKDdndQjFrH12K0SzPCd2M7lH7tZzxMGUrtWEm-B9cxy4trU1agQ/exec"
SESSION_ID_FILE = "/tmp/vavoo_session_id"
STATS_DISABLE_FILE = "/etc/enigma2/disable_vavoo_stats"

_HTTP_TIMEOUT = 20


def _http_post(url, payload):
    try:
        # Python 3
        from urllib.request import (
            Request, HTTPRedirectHandler, build_opener)
    except ImportError:
        # Python 2
        from urllib2 import (
            Request, HTTPRedirectHandler, build_opener)

    try:
        data = json.dumps(payload).encode('utf-8')
        headers = {'Content-Type': 'application/json'}
        req = Request(url, data=data, headers=headers)

        # Google Apps Script /exec URLs answer every request, including
        # POSTs, with a 302 to a one-time googleusercontent.com execution
        # URL. urllib's default HTTPRedirectHandler follows that redirect
        # by converting the POST into a bodyless GET (matches legacy
        # browser behavior) - silently dropping the JSON payload before
        # it ever reaches the script. Preserve method+body across
        # redirects instead of letting that happen.
        class PreservePostRedirectHandler(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                if code in (301, 302, 303) and req.get_method() == 'POST':
                    new_req = Request(
                        newurl, data=req.data, headers=req.headers)
                    new_req.get_method = lambda: 'POST'
                    return new_req
                return HTTPRedirectHandler.redirect_request(
                    self, req, fp, code, msg, headers, newurl)

        opener = build_opener(PreservePostRedirectHandler)
        response = opener.open(req, timeout=_HTTP_TIMEOUT)
        return response.read()
    except Exception as e:
        error("HTTP POST error: {}".format(e))
        return None


class AnonymousStats(object):
    def __init__(self):
        self._session_id = None

    def _get_or_create_session_id(self):
        """Return (session_id, already_sent) for this boot.

        SESSION_ID_FILE lives in /tmp, which is wiped on reboot, so an
        existing file means we already recorded+sent a startup event
        earlier in this same boot - reuse that id and skip sending
        again. Only generate (and later persist) a fresh id when no
        file exists yet.
        """
        if os.path.exists(SESSION_ID_FILE):
            try:
                with open(SESSION_ID_FILE, "r") as f:
                    existing = f.read().strip()
                if existing:
                    return existing, True
            except Exception as e:
                debug("Could not read existing session id file: {}".format(e))
        seed = "{}_{}_{}".format(
            time.time(),
            os.getpid(),
            random.randint(
                1,
                1000000))
        return hashlib.md5(seed.encode("utf-8")).hexdigest()[:16], False

    def _is_disabled(self):
        return os.path.exists(STATS_DISABLE_FILE)

    def _mark_session_sent(self):
        try:
            dirname = os.path.dirname(SESSION_ID_FILE)
            if dirname and not os.path.exists(dirname):
                os.makedirs(dirname)
            with open(SESSION_ID_FILE, "w") as f:
                f.write(self._session_id)
        except Exception as e:
            debug("Could not write session id file, startup stats may "
                  "resend on next restart this boot: {}".format(e))

    # ── Startup stats ───────────────────────────────────────────────────────

    def record_startup(self):
        if self._is_disabled():
            debug("Stats disabled")
            return
        self._session_id, already_sent = self._get_or_create_session_id()
        if already_sent:
            debug("Stats already sent for this session: {}".format(
                self._session_id[:16]))
            return
        debug(
            "Recording startup - Session ID: {}".format(self._session_id[:16]))
        self._send_in_background()

    def _send_in_background(self):
        def _send():
            try:
                if self._is_disabled():
                    debug("Stats disabled by user")
                    return

                payload = {
                    "event": "plugin_startup",
                    "session_id": self._session_id,
                    "plugin_name": "vavoo",
                    "plugin_version": __version__,
                    "timestamp": int(time.time()),
                    "date": time.strftime("%Y-%m-%d")
                }

                debug("Sending stats to {}...".format(STATS_SERVER_URL))
                debug(
                    "Payload: event={}, session={}, version={}".format(
                        payload['event'],
                        payload['session_id'],
                        payload['plugin_version']))

                result = _http_post(STATS_SERVER_URL, payload)

                if result:
                    self._mark_session_sent()
                    debug("Stats sent successfully!")
                else:
                    error("Stats send failed - no response")

            except Exception as e:
                error("Stats send error: {}".format(e))
                import traceback
                error(traceback.format_exc())

        t = threading.Thread(target=_send)
        t.daemon = True
        t.start()

    # ── Heartbeat ───────────────────────────────────────────────────────────

    def start_heartbeat(self):
        if self._is_disabled() or hasattr(
                self, '_heartbeat_active') and self._heartbeat_active:
            return

        self._heartbeat_active = True
        debug("Heartbeat started for session: {}".format(
            self._session_id[:16]))
        self._send_heartbeat()

    def _send_heartbeat(self):
        if not getattr(self, '_heartbeat_active', False):
            debug("Heartbeat not active, skipping send")
            return
        # Defense-in-depth: the only other enforcement point is an
        # external stop_heartbeat() call (from plugin.py, wrapped in a
        # broad try/except that would silently swallow any error and
        # leave the heartbeat running) - unlike record_startup()'s
        # _send(), this didn't re-check the opt-out flag itself, so a
        # disable file created any way other than the exact config-save
        # code path kept heartbeats firing every 5 minutes regardless.
        if self._is_disabled():
            debug("Stats disabled by user, skipping heartbeat")
            return

        payload = {
            "event": "heartbeat",
            "session_id": self._session_id,
            "plugin_name": "vavoo",
            "plugin_version": __version__,
            "timestamp": int(time.time()),
            "date": time.strftime("%Y-%m-%d %H:%M:%S")
        }
        debug("Sending heartbeat...")
        # _http_post blocks for up to _HTTP_TIMEOUT on a slow/unreachable
        # server. The first call runs synchronously from start_heartbeat()
        # (called from MainVavoo.__init__ on the UI/reactor thread), and
        # later calls run from this same eTimer callback every 5 minutes -
        # so send it in a background thread to avoid freezing the UI.
        t = threading.Thread(
            target=_http_post, args=(
                STATS_SERVER_URL, payload))
        t.daemon = True
        t.start()

        if self._heartbeat_active:
            # Reuse one persistent timer across cycles instead of
            # allocating and reconnecting a new eTimer every 5 minutes.
            if getattr(self, '_heartbeat_timer', None) is None:
                self._heartbeat_timer = eTimer()
                self._heartbeat_timer_conn = timer_connect(
                    self._heartbeat_timer, self._send_heartbeat)
            self._heartbeat_timer.start(300000, True)

    def stop_heartbeat(self):
        self._heartbeat_active = False
        if hasattr(self, '_heartbeat_timer') and self._heartbeat_timer:
            try:
                self._heartbeat_timer.stop()
            except BaseException:
                pass
            self._heartbeat_timer = None
        debug("Heartbeat stopped")


# ── Singleton API ───────────────────────────────────────────────────────


_stats_instance = None
_stats_instance_lock = threading.Lock()


def get_stats_collector():
    global _stats_instance
    if _stats_instance is None:
        with _stats_instance_lock:
            if _stats_instance is None:
                _stats_instance = AnonymousStats()
    return _stats_instance


def record_anonymous_startup():
    get_stats_collector().record_startup()


def is_stats_enabled():
    return not os.path.exists(STATS_DISABLE_FILE)


def start_heartbeat():
    collector = get_stats_collector()
    if collector._session_id:
        collector.start_heartbeat()
    else:
        debug("Cannot start heartbeat: no session yet")


def stop_heartbeat():
    get_stats_collector().stop_heartbeat()
