# -*- coding: utf-8 -*-
"""What the proxy serves to a phone on the same network (2.00):

- Favourites from the phone (the Android app's FavTransfer, this box
  the device that gets them): the screen shows a QR code of
  http://<box>:4323/<key>; the phone's camera opens it, the page opens
  Vavoo Stream there, which sends its favourites and their folders with
  POST /<key>/favourites ({"format": "vavoo_favourites", "favourites":
  [channel], "folders": {id: folder}}) and gets {"added", "received"}.
  The key is new each time and works while the screen is open.
- The remote in the browser (below): http://<box>:4323/remote/<key>.

The proxy's handler (vavoo_proxy.VavooHTTPHandler) asks handle() before
its 404, for GET and POST: None = not ours. Every path carries a random
key; anything else is a 404. No screen code here: the screens open and
close what is served (open_transfer() / close_transfer()).
"""
from __future__ import absolute_import, division, print_function

import binascii
import hmac
import json
import os
import re
import socket
import sys
import threading
import time

from . import vavoo_theme

try:
    from .vUtils import make_print
    print = make_print("WEB")
except Exception:
    pass

PY2 = sys.version_info[0] == 2
if PY2:
    text_type = unicode  # noqa: F821
    from urllib import quote as _quote, unquote as _unquote
else:
    text_type = str
    from urllib.parse import quote as _quote, unquote as _unquote

TRANSFER_FORMAT = "vavoo_favourites"
APP_SCHEME = "vavoostream"
APP_PACKAGE = "com.qu4k3.vavoo"
# the most a phone may send (the app's MAX_BODY)
MAX_BODY = 4 * 1024 * 1024
_KEY_RE = re.compile(r"^[0-9a-f]{16}$")


def to_text(value):
    if value is None:
        return u""
    if isinstance(value, text_type):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", "ignore")
    return text_type(value)


def new_key():
    """16 hex characters from 8 random bytes (the app's key)."""
    return binascii.hexlify(os.urandom(8)).decode("ascii")


def same_key(given, key):
    """Compared in constant time (no guessing it a character at a time)."""
    if not key or not given:
        return False
    try:
        return hmac.compare_digest(to_text(given).encode("utf-8"),
                                   to_text(key).encode("utf-8"))
    except AttributeError:          # (Python 2.7 before 2.7.7)
        return to_text(given) == to_text(key)


def lan_address():
    """This box's address on the local network, or None (no route out:
    a phone could not reach it either). A UDP "connect" sends nothing."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.settimeout(2)
            s.connect(("10.255.255.255", 1))
            address = s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        return None
    if not address or address.startswith("127.") or address == "0.0.0.0":
        return None
    return address


class Request(object):
    """What the proxy's handler got: method, path (no query), query
    ({name: [text]}), client (its address), body (bytes, POST)."""

    def __init__(self, method, path, query=None, client="", body=None,
                 headers=None):
        self.method = method
        self.path = path or "/"
        self.query = query or {}
        self.client = client or ""
        self.body = body
        self.headers = headers or {}

    def arg(self, name, default=u""):
        values = self.query.get(name)
        return to_text(values[0]) if values else default


class Response(object):
    def __init__(self, status, body=b"", content_type="text/plain",
                 headers=None):
        self.status = status
        if isinstance(body, text_type):
            body = body.encode("utf-8")
        self.body = body
        self.content_type = content_type
        self.headers = headers or {}


def json_response(data, status=200):
    return Response(status, json.dumps(data, ensure_ascii=False),
                    "application/json; charset=utf-8",
                    {"Cache-Control": "no-store"})


def html_escape(text):
    return (to_text(text).replace(u"&", u"&amp;").replace(u"<", u"&lt;")
            .replace(u">", u"&gt;").replace(u'"', u"&quot;")
            .replace(u"'", u"&#39;"))


def channel_id_of(url):
    """The catalog id in a proxy address (/vavoo?channel=<id>), or ""."""
    url = to_text(url)
    if "vavoo?channel=" not in url:
        return u""
    part = url.split("vavoo?channel=", 1)[1].split("&")[0].split("#")[0]
    try:
        if PY2:
            return _unquote(part.encode("utf-8")).decode("utf-8", "ignore")
        return _unquote(part)
    except Exception:
        return part


def proxy_channel_url(channel_id, host="127.0.0.1", port=4323):
    """A channel's address as the lists give it (vavoo_proxy's
    channel_rows())."""
    channel_id = to_text(channel_id)
    if PY2:
        quoted = _quote(channel_id.encode("utf-8"), safe="")
    else:
        quoted = _quote(channel_id, safe="")
    return "http://%s:%d/vavoo?channel=%s" % (host, port, quoted)


# ------------------------------------------------- favourites from a phone

class _Transfer(object):
    """One open "Favourites from the phone" screen at a time."""

    def __init__(self):
        self.lock = threading.Lock()
        self.key = None
        self.sends = 0
        self.received = 0
        self.added = 0
        self.last = 0

    def open(self):
        with self.lock:
            self.key = new_key()
            self.sends = self.received = self.added = 0
            self.last = 0
            return self.key

    def close(self, key=None):
        with self.lock:
            if key is None or key == self.key:
                self.key = None

    def state(self):
        """(sends, received, added, when) of the open transfer."""
        with self.lock:
            return self.sends, self.received, self.added, self.last


TRANSFER = _Transfer()


def open_transfer():
    return TRANSFER.open()


def close_transfer(key=None):
    TRANSFER.close(key)


def transfer_state():
    return TRANSFER.state()


def transfer_url(host, port, key):
    return "http://%s:%d/%s" % (host, port, key)


def app_link(host, port, key):
    return "%s://send?h=%s&p=%d&k=%s" % (APP_SCHEME, _quote(host), port, key)


def intent_link(host, port, key):
    """Chrome's form of app_link(): opens the app by its package."""
    return "intent://send?h=%s&p=%d&k=%s#Intent;scheme=%s;package=%s;end" % (
        _quote(host), port, key, APP_SCHEME, APP_PACKAGE)


def _texts():
    """The page's words, in the box's language (the plugin's gettext).
    Each a literal _("..."): update_translations.py finds only those."""
    try:
        from . import _
    except Exception:
        def _(text):
            return text
    return dict((key, to_text(value)) for key, value in (
        ("title", _("Vavoo Stream: favourites to the box")),
        ("text", _("Open Vavoo Stream on this phone: it sends its "
                   "favourites and their folders to the box.")),
        ("button", _("Open Vavoo Stream")),
        ("other", _("The button does nothing? Try this link")),
        ("install", _("Vavoo Stream is the Android app: install it on "
                      "the phone first.")),
    ))


def transfer_page(host, port, key):
    """The page the phone's camera opens: a button into the app. In the
    colours of the box's theme (no font nor picture: it is seen for a
    moment, and /remote/ may be off)."""
    t = _texts()
    look = vavoo_theme.web_look(_theme())
    return u"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="{bg}">
<title>{title}</title><style>
body{{background:{bg};color:{title_color};font-family:system-ui,sans-serif;
margin:0;padding:32px 24px;text-align:center}}
h2{{font-weight:600}}p{{font-size:17px;line-height:1.5;color:{text_color}}}
a{{color:{accent}}}.b{{display:inline-block;margin:18px 0;padding:16px 28px;
border-radius:{radius};background:linear-gradient(90deg,{sel},{sel2});
color:white;text-decoration:none;font-size:19px;font-weight:600}}
</style></head><body>
<h2>{title}</h2><p>{text}</p>
<a class="b" href="{intent}">{button}</a>
<p><a href="{app}">{other}</a></p><p>{install}</p></body></html>""".format(
        bg=look["bg"], title_color=look["title"], text_color=look["text"],
        accent=look["accent"], radius=look["r-btn"], sel=look["sel"],
        sel2=look["sel2"],
        title=html_escape(t["title"]), text=html_escape(t["text"]),
        button=html_escape(t["button"]), other=html_escape(t["other"]),
        install=html_escape(t["install"]),
        intent=html_escape(intent_link(host, port, key)),
        app=html_escape(app_link(host, port, key)))


def parse_transfer(body):
    """(channels, folders) from the app's JSON, or None when it is not
    a transfer (FavTransfer.parse()): channels need an id and a url."""
    try:
        data = json.loads(to_text(body))
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("format") != TRANSFER_FORMAT:
        return None
    channels = []
    for entry in data.get("favourites") or ():
        if not isinstance(entry, dict):
            continue
        channel_id = to_text(entry.get("id")).strip()
        if not channel_id or not to_text(entry.get("url")).strip():
            continue
        channels.append({
            "id": channel_id,
            "name": to_text(entry.get("name")).strip() or channel_id,
            "logo": to_text(entry.get("logo")).strip(),
            "group": to_text(entry.get("group")).strip(),
            "country": to_text(entry.get("country")).strip()})
    folders = {}
    raw = data.get("folders")
    if isinstance(raw, dict):
        for key, value in raw.items():
            value = to_text(value).strip()
            if value:
                folders[to_text(key)] = value[:40]
    return channels, folders


def receive_favourites(channels, folders, store, country_code=None,
                       host="127.0.0.1", port=4323):
    """The phone's favourites into the box's (vavoo_store, one write):
    at the end of the list in the phone's order, with their folders; a
    channel the box has already keeps its place (it gets the phone's
    folder when it has none). Returns how many were new."""
    have = {}
    for entry in store.load_favourites():
        have.setdefault(channel_id_of(entry.get("url")), entry.get("url"))
    codes = {}
    batch = []
    for channel in channels:
        country = channel["country"]
        if country not in codes:
            code = u""
            if country_code is not None and country:
                try:
                    code = to_text(country_code(country) or u"")
                except Exception:
                    code = u""
            codes[country] = code
        batch.append({
            "name": channel["name"],
            # (the address the box has for it, else the lists' own)
            "url": have.get(channel["id"]) or
            proxy_channel_url(channel["id"], host, port),
            "country_name": country or None,
            "country_code": codes[country] or None,
            "logo": channel["logo"] or None,
            "folder": folders.get(channel["id"]) or u""})
    return store.merge_favourites(batch)


# ------------------------------------------------------------- the remote
#
# The remote in the phone's browser (Settings -> Connection -> Remote in
# the browser, off by default): http://<box>:4323/remote/<key>, the key
# kept in vavoo_web.json until "New key". The page (web/remote.html)
# lists the favourites, the countries' channels, a search, On now and
# the recordings; OK plays a channel on the TV, and it adds / removes
# favourites, sets alerts, deletes timers, alerts and recordings. What
# needs the PIN is never listed nor played (is_channel_locked(): also
# while the box is unlocked). Only from the home network (private
# addresses), every change a POST with the X-Vavoo-Remote header (a
# page elsewhere cannot send it without asking first - CORS).

REMOTE_FORMAT = "vavoo_web"
REMOTE_FILE = "vavoo_web.json"
REMOTE_HEADER = "x-vavoo-remote"
# a search gives at most this many channels; a list this many
SEARCH_MAX = 150
LIST_MAX = 3000
_remote_lock = threading.Lock()
_hooks = {}


def set_actions(**hooks):
    """What the screens give the remote (ui_guide.register_web_remote()):
    enabled(), grouped(), play(channel), stop(), zap(step), playing(),
    on_now(theme), recordings(), delete_recording(id), alert(text, record),
    standby(), theme() (Settings -> Theme: the pages' look)."""
    _hooks.update(hooks)


def _hook(name, *args):
    fn = _hooks.get(name)
    if fn is None:
        raise LookupError(name)
    return fn(*args)


def _theme():
    """The box's theme (Settings -> Theme) for the pages; Prism when the
    screens have not said."""
    try:
        return vavoo_theme.normalize_theme(_hook("theme"))
    except Exception:
        return vavoo_theme.DEFAULT_THEME


def remote_enabled():
    try:
        return bool(_hook("enabled"))
    except Exception:
        return False


def _remote_path():
    from . import vavoo_store
    return os.path.join(vavoo_store.DATA_DIR, REMOTE_FILE)


def _write_remote(key):
    path = _remote_path()
    temp = path + ".tmp"
    try:
        with open(temp, "w") as f:
            f.write(json.dumps({"format": REMOTE_FORMAT, "remote_key": key}))
        os.rename(temp, path)
        return True
    except Exception as e:
        print("[Remote] key not saved: %r" % (e,))
        return False


def remote_key():
    """The remote's key: the one kept, else a new one (kept)."""
    with _remote_lock:
        try:
            with open(_remote_path()) as f:
                data = json.loads(f.read())
            key = to_text(data.get("remote_key")) if isinstance(
                data, dict) else u""
            if _KEY_RE.match(key):
                return str(key)
        except Exception:
            pass
        key = new_key()
        _write_remote(key)
        return key


def new_remote_key():
    """A new key: the old address stops working at once."""
    with _remote_lock:
        key = new_key()
        _write_remote(key)
        return key


def remote_url(host, port, key):
    return "http://%s:%d/remote/%s" % (host, port, key)


def is_private_address(address):
    """The box itself or the home network: loopback, 10/8, 172.16/12,
    192.168/16, link-local, IPv6 unique-local / link-local (also as an
    IPv4 address in IPv6)."""
    address = to_text(address).strip().lower()
    if address.startswith(u"::ffff:"):
        address = address[7:]
    if address in (u"::1", u"localhost"):
        return True
    if u":" in address:
        return address.startswith((u"fc", u"fd", u"fe8", u"fe9", u"fea",
                                   u"feb"))
    try:
        parts = [int(x) for x in address.split(u".")]
    except ValueError:
        return False
    if len(parts) != 4 or any(not 0 <= x <= 255 for x in parts):
        return False
    a, b = parts[0], parts[1]
    return a in (10, 127) or (a == 172 and 16 <= b <= 31) or \
        (a == 192 and b == 168) or (a == 169 and b == 254)


def _country_code(country):
    try:
        from .vUtils import get_country_code
        return to_text(get_country_code(country) or u"")
    except Exception:
        return u""


def _peek_now(name, code):
    """What is on now, from the guides in memory (never a download)."""
    if not code:
        return None
    try:
        from .vUtils import peek_now_next
        answer = peek_now_next(name, code)
    except Exception:
        return None
    if not answer or answer[0] != "ok" or answer[1] is None:
        return None
    current = answer[1]
    if not current[0] <= time.time() < current[1]:
        return None
    return {"title": to_text(current[2]), "start": int(current[0]),
            "stop": int(current[1])}


def channel_json(name, url, country, code=None, logo=u"", category=u"",
                 fav=None, now=True):
    name = to_text(name)
    country = to_text(country)
    code = to_text(code) if code else _country_code(country)
    url = to_text(url)
    if fav is None:
        from . import vavoo_store
        fav = vavoo_store.is_favourite(url)
    out = {"name": name, "url": url, "country": country, "code": code,
           "logo": to_text(logo) if to_text(logo).startswith(
               (u"http://", u"https://")) else u"",
           "category": to_text(category), "fav": bool(fav)}
    if now:
        out["now"] = _peek_now(name, code)
    return out


def _locked(name, country=None, group=None):
    from . import vavoo_store
    try:
        return vavoo_store.is_channel_locked(name, country or None,
                                             group or None)
    except Exception:
        return True


def _visible_countries(proxy):
    from . import vavoo_store
    if proxy is None or not getattr(proxy, "initialized", False):
        return []
    return [c for c in vavoo_store.visible_countries(
        list(proxy.countries_list)) if not _locked(u"", c)]


def _rows_of(proxy, country, grouped=True):
    try:
        return proxy.channel_rows(country, grouped) or []
    except Exception as e:
        print(u"[Remote] %s: %r" % (to_text(country), e))
        return []


def _grouped():
    """Group Sources (the lists' setting), from the screens."""
    try:
        return bool(_hook("grouped"))
    except Exception:
        return True


def api_countries(proxy):
    counts = {}
    try:
        counts = proxy.country_counts(_grouped()) or {}
    except Exception:
        pass
    return {"countries": [
        {"name": to_text(c), "code": _country_code(c),
         "count": counts.get(to_text(c).lower(), 0)}
        for c in _visible_countries(proxy)]}


def api_channels(proxy, country):
    country = to_text(country)
    if not any(c == country for c in _visible_countries(proxy)):
        return None
    code = _country_code(country)
    from . import vavoo_store
    favs = set(vavoo_store.favourite_urls())
    out = []
    for row in _rows_of(proxy, country, _grouped())[:LIST_MAX]:
        if not isinstance(row, dict) or not row.get("url"):
            continue
        name = to_text(row.get("name"))
        category = to_text(row.get("category"))
        if _locked(name, country, category):
            continue
        out.append(channel_json(name, row["url"], country, code,
                                row.get("logo"), category,
                                to_text(row["url"]) in favs))
    return {"channels": out}


def api_search(proxy, query):
    from . import vavoo_store
    query = to_text(query).strip()
    if len(query) < 2:
        return {"channels": [], "short": True}
    favs = set(vavoo_store.favourite_urls())
    items = []
    grouped = _grouped()
    for country in _visible_countries(proxy):
        for row in _rows_of(proxy, country, grouped):
            if isinstance(row, dict) and row.get("url") and row.get("name"):
                items.append((country, row))
    found = vavoo_store.search(items, query,
                               lambda item: to_text(item[1].get("name")))
    out = []
    for country, row in found:
        name = to_text(row.get("name"))
        category = to_text(row.get("category"))
        if _locked(name, country, category):
            continue
        out.append(channel_json(name, row["url"], country, None,
                                row.get("logo"), category,
                                to_text(row["url"]) in favs))
        if len(out) >= SEARCH_MAX:
            break
    return {"channels": out}


def api_favourites():
    from . import vavoo_store
    out = []
    for entry in vavoo_store.load_favourites():
        name = entry.get("name")
        country = entry.get("country_name")
        if _locked(name, country):
            continue
        item = channel_json(name, entry.get("url"), country,
                            entry.get("country_code"), entry.get("logo"),
                            u"", True)
        item["folder"] = to_text(entry.get("folder"))
        out.append(item)
    return {"channels": out}


def _channel_facts(proxy, url):
    """(name, country, group, logo) of a proxy address, from the catalog
    (the first source of a group), else from the favourites; None when
    it is no channel of the box."""
    channel_id = channel_id_of(url)
    if not channel_id:
        return None
    candidates = []
    if proxy is not None:
        try:
            candidates = proxy._channel_candidates(channel_id) or []
        except Exception:
            candidates = []
    if candidates and isinstance(candidates[0], dict):
        c = candidates[0]
        return (to_text(c.get("name")), to_text(c.get("country")),
                to_text(c.get("group")), to_text(c.get("logo")))
    from . import vavoo_store
    entry = vavoo_store.find_favourite(url)
    if entry is None:
        for e in vavoo_store.load_favourites():
            if channel_id_of(e.get("url")) == channel_id:
                entry = e
                break
    if entry is None:
        return None
    return (to_text(entry.get("name")), to_text(entry.get("country_name")),
            u"", to_text(entry.get("logo")))


def _body_json(request):
    try:
        data = json.loads(to_text(request.body or b"{}"))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _channel_from(proxy, data):
    """The channel a POST names ({"url", "name"}), checked: a channel
    of the box, not one that needs the PIN. (channel, None) or (None,
    the error Response)."""
    url = to_text(data.get("url"))
    facts = _channel_facts(proxy, url)
    if facts is None:
        return None, json_response({"error": "unknown channel"}, 404)
    name, country, group, logo = facts
    if _locked(name, country, group) or _locked(
            to_text(data.get("name")), country, group):
        return None, json_response({"error": "locked"}, 403)
    shown = to_text(data.get("name")).strip()[:80] or name
    channel = {"name": shown, "url": proxy_channel_url(channel_id_of(url)),
               "country_name": country or None,
               "country_code": _country_code(country) or None,
               "logo": to_text(data.get("logo")) or logo or u""}
    return channel, None


def _remote_texts():
    """The remote's words, in the box's language. Each a literal
    _("..."): update_translations.py finds only those (2.00 passed them
    as variables, and no language had them)."""
    try:
        from . import _
    except Exception:
        def _(text):
            return text
    words = (
        ("title", _("Vavoo remote")),
        ("favourites", _("Favourites")), ("countries", _("Countries")),
        ("search", _("Search")), ("onnow", _("On now")),
        ("recordings", _("Recordings")),
        ("play", _("Play on the TV")), ("stop", _("Stop")),
        ("prev", _("CH -")), ("next", _("CH +")),
        ("playing", _("On the TV")),
        ("nothing", _("Nothing plays in the plugin")),
        ("search_hint", _("Channel name (2 letters or more)")),
        ("none", _("Nothing here")), ("loading", _("Loading...")),
        ("error", _("The box did not answer")),
        ("added", _("Added to the favourites")),
        ("removed", _("Removed from the favourites")),
        ("sent", _("Sent to the TV")),
        ("standby", _("The box is in standby")),
        ("all", _("All")), ("sport", _("Sport")), ("movies", _("Movies")),
        ("series", _("Series")), ("news", _("News")), ("kids", _("Kids")),
        ("docs", _("Documentaries")),
        ("missing", _("No guide in memory yet for: {}")),
        ("alert", _("New alert")),
        ("alert_hint", _("A word: a team, a series, a name")),
        ("remind", _("Remind me")), ("record", _("Record")),
        ("alert_set", _("Alert set: {}")),
        ("rules", _("Alerts")), ("timers", _("Timers")),
        ("recs", _("Recordings")), ("delete", _("Delete")),
        ("confirm", _("Delete \"{}\"?")), ("deleted", _("Deleted")),
        ("rec_now", _("Recording")), ("min", _("{} min")),
        ("back", _("Back")), ("left", _("{} min left")),
    )
    return dict((key, to_text(value)) for key, value in words)


def _web_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def remote_page():
    """web/remote.html with the texts in the box's language and the look
    of its theme."""
    with open(os.path.join(_web_dir(), "remote.html"), "rb") as f:
        page = f.read().decode("utf-8")
    texts = json.dumps(_remote_texts(), ensure_ascii=False)
    # (no "</script>" can end the block early)
    texts = texts.replace(u"<", u"\\u003c").replace(u">", u"\\u003e")
    try:
        from . import __version__
    except Exception:
        __version__ = u""
    theme = _theme()
    look = to_text(vavoo_theme.web_css(
        theme, "/remote/%s/" % remote_key(), __version__))
    page = page.replace(u"/*LOOK*/", look).replace(
        u"{{THEME_COLOR}}", to_text(vavoo_theme.web_look(theme)["bg"]))
    return page.replace(u"/*TEXTS*/{}", texts).replace(
        u"{{VERSION}}", html_escape(__version__))


LOOK_TYPES = {"regular": "font/ttf", "bold": "font/ttf", "bg": "image/jpeg"}


def look_file(theme, part):
    """GET /remote/<key>/look/<theme>/<part>: a theme's font or plain
    background (vavoo_theme.web_files(): names from its tables, never a
    path from the request)."""
    if theme not in vavoo_theme.MODERN_THEMES or part not in LOOK_TYPES:
        return Response(404, "Not found")
    path = vavoo_theme.web_files(theme).get(part)
    if not path:
        return Response(404, "Not found")
    try:
        with open(path, "rb") as f:
            body = f.read()
    except (IOError, OSError) as e:
        print("[Remote] no %s/%s: %r" % (theme, part, e))
        return Response(404, "Not found")
    return Response(200, body, LOOK_TYPES[part],
                    {"Cache-Control": "private, max-age=604800"})


def _remote_get(name, request, proxy):
    if name == "state":
        state = {"playing": None, "standby": False}
        try:
            state["playing"] = _hook("playing")
        except Exception:
            pass
        try:
            state["standby"] = bool(_hook("standby"))
        except Exception:
            pass
        return json_response(state)
    if name == "countries":
        return json_response(api_countries(proxy))
    if name == "channels":
        answer = api_channels(proxy, request.arg("country"))
        if answer is None:
            return json_response({"error": "unknown country"}, 404)
        return json_response(answer)
    if name == "search":
        return json_response(api_search(proxy, request.arg("q")))
    if name == "favourites":
        return json_response(api_favourites())
    if name == "onnow":
        theme = request.arg("theme") or None
        return json_response(_hook("on_now", theme))
    if name == "recordings":
        return json_response(_hook("recordings"))
    return None


def _remote_post(name, request, proxy):
    data = _body_json(request)
    if data is None:
        return json_response({"error": "not JSON"}, 400)
    if name in ("play", "fav"):
        channel, error = _channel_from(proxy, data)
        if error is not None:
            return error
        if name == "play":
            if _hooks.get("standby") is not None and _hook("standby"):
                return json_response({"error": "standby"}, 409)
            _hook("play", channel)
            print(u"[Remote] play %s" % to_text(channel["name"]))
            return json_response({"ok": True})
        from . import vavoo_store
        if data.get("on"):
            vavoo_store.add_favourite(
                channel["name"], channel["url"], channel["country_name"],
                channel["country_code"], channel["logo"] or None)
        else:
            vavoo_store.remove_favourite(channel["url"])
        return json_response({"ok": True,
                              "fav": vavoo_store.is_favourite(
                                  channel["url"])})
    if name == "stop":
        return json_response({"ok": bool(_hook("stop"))})
    if name == "zap":
        try:
            step = 1 if int(data.get("step", 1)) > 0 else -1
        except (TypeError, ValueError):
            step = 1
        return json_response({"ok": bool(_hook("zap", step))})
    if name == "alert":
        text = u" ".join(to_text(data.get("text")).split())[:80]
        if len(text) < 2:
            return json_response({"error": "too short"}, 400)
        _hook("alert", text, bool(data.get("record")))
        return json_response({"ok": True, "text": text})
    if name == "delete":
        return _remote_delete(to_text(data.get("kind")), data.get("id"))
    return None


def _remote_delete(kind, item_id):
    from . import vavoo_store
    if kind == "timer":
        for timer in vavoo_store.load_timers():
            if to_text(timer.get("id")) == to_text(item_id):
                if _locked(timer.get("name"), timer.get("country")):
                    break
                vavoo_store.remove_timer(timer["id"])
                return json_response({"ok": True})
    elif kind == "rule":
        for rule in vavoo_store.load_rules():
            if to_text(rule.get("id")) == to_text(item_id):
                if _locked(rule.get("name"), rule.get("country")):
                    break
                vavoo_store.remove_rule(rule["id"])
                return json_response({"ok": True})
    elif kind == "recording":
        if _hook("delete_recording", to_text(item_id)):
            return json_response({"ok": True})
    return json_response({"error": "not found"}, 404)


def _remote(request, parts, proxy, port):
    if not remote_enabled():
        return Response(404, "Not found")
    if not is_private_address(request.client):
        return Response(403, "Only from the home network")
    if not parts or not same_key(parts[0], remote_key()):
        return Response(404, "Not found")
    if len(parts) == 1 and request.method == "GET":
        try:
            return Response(200, remote_page(), "text/html; charset=utf-8",
                            {"Cache-Control": "no-store",
                             "X-Frame-Options": "DENY",
                             "Referrer-Policy": "no-referrer"})
        except Exception as e:
            print("[Remote] no page: %r" % (e,))
            return Response(500, "No page")
    if len(parts) == 4 and parts[1] == "look" and request.method == "GET":
        return look_file(parts[2], parts[3])
    if len(parts) != 3 or parts[1] != "api":
        return Response(404, "Not found")
    try:
        if request.method == "GET":
            answer = _remote_get(parts[2], request, proxy)
        elif request.method == "POST":
            if to_text(request.headers.get(REMOTE_HEADER)) != u"1":
                return Response(403, "Not from the remote's page")
            answer = _remote_post(parts[2], request, proxy)
        else:
            answer = None
    except LookupError:
        return json_response({"error": "not ready"}, 503)
    return answer if answer is not None else Response(404, "Not found")


# --------------------------------------------------------------- requests

def handle(request, proxy=None, port=4323):
    """The proxy's request, if it is one of ours: a Response, else None
    (the proxy goes on to its 404)."""
    parts = [p for p in request.path.split("/") if p]
    if not parts:
        return None
    if parts[0] == "remote":
        return _remote(request, parts[1:], proxy, port)
    if not _KEY_RE.match(parts[0]):
        return None
    key = TRANSFER.key
    if not same_key(parts[0], key):
        return Response(404, "Not found")
    if not is_private_address(request.client):
        return Response(403, "Only from the home network")
    if request.method == "GET" and len(parts) == 1:
        host = lan_address() or "127.0.0.1"
        return Response(200, transfer_page(host, port, key),
                        "text/html; charset=utf-8",
                        {"Cache-Control": "no-store"})
    if request.method == "POST" and parts[1:] == ["favourites"]:
        body = request.body or b""
        if not body or len(body) > MAX_BODY:
            return Response(413, "Too large")
        got = parse_transfer(body)
        if got is None:
            return Response(400, "Not favourites")
        from . import vavoo_store
        try:
            from .vUtils import get_country_code
        except Exception:
            get_country_code = None
        channels, folders = got
        added = receive_favourites(channels, folders, vavoo_store,
                                   get_country_code, "127.0.0.1", port)
        with TRANSFER.lock:
            TRANSFER.sends += 1
            TRANSFER.received += len(channels)
            TRANSFER.added += added
            TRANSFER.last = time.time()
        print("[Transfer] %d favourites received, %d new" % (
            len(channels), added))
        return json_response({"added": added, "received": len(channels)})
    return Response(404, "Not found")
