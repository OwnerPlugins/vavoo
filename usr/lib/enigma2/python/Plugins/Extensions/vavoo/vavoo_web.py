# -*- coding: utf-8 -*-
"""What the proxy serves to a phone on the same network (2.00):

- Favourites from the phone (the Android app's FavTransfer, this box
  the device that gets them): the screen shows a QR code of
  http://<box>:4323/<key>; the phone's camera opens it, the page opens
  Vavoo Stream there, which sends its favourites and their folders with
  POST /<key>/favourites ({"format": "vavoo_favourites", "favourites":
  [channel], "folders": {id: folder}}) and gets {"added", "received"}.
  The key is new each time and works while the screen is open.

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
    """The page's words, in the box's language (the plugin's gettext)."""
    try:
        from . import _
    except Exception:
        def _(text):
            return text
    return dict((key, to_text(_(value))) for key, value in (
        ("title", "Vavoo Stream: favourites to the box"),
        ("text", "Open Vavoo Stream on this phone: it sends its "
                 "favourites and their folders to the box."),
        ("button", "Open Vavoo Stream"),
        ("other", "The button does nothing? Try this link"),
        ("install", "Vavoo Stream is the Android app: install it on the "
                    "phone first."),
    ))


def transfer_page(host, port, key):
    t = _texts()
    return u"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
body{{background:#0e0a1f;color:#fff;font-family:sans-serif;margin:0;
padding:32px 24px;text-align:center}}
h2{{font-weight:600}}p{{font-size:17px;line-height:1.5;color:#d8d0f0}}
a{{color:#b9a0ff}}.b{{display:inline-block;margin:18px 0;padding:16px 28px;
border-radius:14px;background:#7c4dff;color:#fff;text-decoration:none;
font-size:19px;font-weight:600}}</style></head><body>
<h2>{title}</h2><p>{text}</p>
<a class="b" href="{intent}">{button}</a>
<p><a href="{app}">{other}</a></p><p>{install}</p></body></html>""".format(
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


# --------------------------------------------------------------- requests

def handle(request, proxy=None, port=4323):
    """The proxy's request, if it is one of ours: a Response, else None
    (the proxy goes on to its 404)."""
    parts = [p for p in request.path.split("/") if p]
    if not parts or not _KEY_RE.match(parts[0]):
        return None
    key = TRANSFER.key
    if not same_key(parts[0], key):
        return Response(404, "Not found")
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
