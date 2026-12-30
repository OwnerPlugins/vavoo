# -*- coding: utf-8 -*-
"""Favourites from the phone (2.00): the Android app's FavTransfer with
this box the one that gets them. The proxy serves GET /<key> (the page
that opens the app) and POST /<key>/favourites (the app's JSON); a
wrong key, a body too large, not a transfer: 404 / 413 / 400. What
comes goes into the favourites at the end, in the phone's order, with
the folders, once; the Settings row opens the QR screen and its close
ends the key."""
from __future__ import print_function
import json
import os
import socket
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness                                  # noqa: E402
from harness import check, finish               # noqa: E402
plugin = harness.plugin
store = harness.store
vp = plugin.vavoo_proxy
web = plugin.vavoo_web
for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
    os.environ.pop(key, None)

p = vp.VavooProxy()
p.channels_by_country = {}
p.channels_by_id = {}
p.countries_list = ["Portugal"]
p.initialized = True
p.refresh_addon_sig_if_needed = lambda force=False: None
vp.proxy = p
server = vp.ThreadedHTTPServer(("127.0.0.1", 0), vp.VavooHTTPHandler)
t = threading.Thread(target=server.serve_forever)
t.daemon = True
t.start()
PORT = server.server_address[1]


def ask(method, path, body=None, length=None):
    """(status, headers text, body bytes) of a raw HTTP/1.0 request."""
    s = socket.create_connection(("127.0.0.1", PORT), timeout=10)
    try:
        head = "%s %s HTTP/1.0\r\nHost: box\r\n" % (method, path)
        if body is not None or length is not None:
            head += "Content-Length: %d\r\n" % (
                len(body or b"") if length is None else length)
            head += "Content-Type: application/json; charset=utf-8\r\n"
        s.sendall(head.encode("ascii") + b"\r\n" + (body or b""))
        data = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
    finally:
        s.close()
    head, _sep, rest = data.partition(b"\r\n\r\n")
    status = int(head.split(b" ", 2)[1])
    return status, head.decode("latin-1"), rest


def app_payload(channels, folders=None):
    """What FavTransfer.payload() sends (Channel.listToJson keys)."""
    return json.dumps({"format": "vavoo_favourites",
                       "favourites": channels,
                       "folders": folders or {}}).encode("utf-8")


def channel(cid, name, country=u"Portugal"):
    return {"id": cid, "name": name,
            "url": u"https://vavoo.to/play/%s/index.m3u8" % cid,
            "logo": u"https://logo/%s.png" % cid,
            "group": country + u" ➾ Geral", "country": country,
            "epg": u""}


print("== nothing open: every key is a 404, other paths are the proxy's")
web.close_transfer()
status, _h, _b = ask("GET", "/0123456789abcdef")
check(status == 404, "GET /<key> with no transfer open: 404 (%d)" % status)
status, _h, _b = ask("POST", "/0123456789abcdef/favourites", b"{}")
check(status == 404, "POST with no transfer open: 404 (%d)" % status)
status, _h, _b = ask("POST", "/status", b"abc")
check(status == 404, "POST elsewhere: 404 (%d)" % status)
check(ask("GET", "/status")[0] == 200, "/status still the proxy's")

print("== the page")
key = web.open_transfer()
check(len(key) == 16 and all(c in "0123456789abcdef" for c in key),
      "a key of 16 hex characters: %s" % key)
check(web.open_transfer() != key, "a new key each time")
web.close_transfer()
key = web.open_transfer()
web.lan_address = lambda: "192.168.1.23"
status, head, body = ask("GET", "/" + key)
page = body.decode("utf-8")
check(status == 200 and "text/html" in head and "no-store" in head,
      "GET /<key>: 200, html, not kept (%d)" % status)
intent = ("intent://send?h=192.168.1.23&amp;p=%d&amp;k=%s#Intent;"
          "scheme=vavoostream;package=com.qu4k3.vavoo;end" % (vp.PORT, key))
check(intent in page, "the page opens the app by its package (Chrome)")
check("vavoostream://send?h=192.168.1.23&amp;p=%d&amp;k=%s" % (vp.PORT, key)
      in page, "and by its own link (the proxy's port, %d)" % vp.PORT)
check(web.app_link("192.168.1.23", 4323, "ab") ==
      "vavoostream://send?h=192.168.1.23&p=4323&k=ab",
      "the app's link, as FavTransfer.appLink()")
status, _h, _b = ask("GET", "/" + key[:-1] + ("0" if key[-1] != "0" else "1"))
check(status == 404, "another key: 404 (%d)" % status)
status, _h, _b = ask("GET", "/" + key + "/other")
check(status == 404, "another path under the key: 404")

print("== the app sends")
for entry in store.load_favourites():
    store.remove_favourite(entry["url"])
store.add_favourite(u"RTP 1", web.proxy_channel_url(u"pt1"), u"Portugal",
                    u"pt")
sent = [channel(u"pt1", u"RTP 1"), channel(u"pt2", u"SIC Notícias"),
        channel(u"es1", u"La 1", u"Spain"),
        {"id": u"", "name": u"no id", "url": u"x"},
        {"id": u"x9", "name": u"no url", "url": u""},
        channel(u"grp:portugal:tvi", u"TVI")]
folders = {u"pt2": u"Notícias", u"pt1": u"Tudo", u"es1": u"  "}
status, head, body = ask("POST", "/%s/favourites" % key,
                         app_payload(sent, folders))
answer = json.loads(body.decode("utf-8")) if status == 200 else {}
check(status == 200 and "application/json" in head and
      answer == {"added": 3, "received": 4},
      "200 + {added, received} (the app reads added): %r %r"
      % (status, answer))
favs = store.load_favourites()
names = [f["name"] for f in favs]
check(names == [u"RTP 1", u"SIC Notícias", u"La 1", u"TVI"],
      "at the end, in the phone's order, the one there kept: %r" % names)
by_name = dict((f["name"], f) for f in favs)
check(by_name[u"SIC Notícias"]["url"] ==
      "http://127.0.0.1:4323/vavoo?channel=pt2",
      "the box's own address for the channel (the proxy's)")
check(by_name[u"TVI"]["url"] ==
      "http://127.0.0.1:4323/vavoo?channel=grp%3Aportugal%3Atvi",
      "a group id quoted as channel_rows() does")
check(by_name[u"SIC Notícias"].get("folder") == u"Notícias" and
      by_name[u"RTP 1"].get("folder") == u"Tudo" and
      not by_name[u"La 1"].get("folder"),
      "the folders (a blank one is none; one there already gets it)")
check(by_name[u"La 1"].get("country_name") == u"Spain" and
      by_name[u"SIC Notícias"].get("logo") == u"https://logo/pt2.png",
      "country and logo kept")
check(web.transfer_state()[:3] == (1, 4, 3),
      "the screen's state: one send, 4 received, 3 new")
status, _h, body = ask("POST", "/%s/favourites" % key,
                       app_payload(sent, folders))
check(status == 200 and json.loads(body.decode("utf-8"))["added"] == 0 and
      len(store.load_favourites()) == 4, "sent again: nothing new")

print("== what is refused")
status, _h, _b = ask("POST", "/%s/favourites" % key, b'{"format": "x"}')
check(status == 400, "not a transfer: 400 (%d)" % status)
status, _h, _b = ask("POST", "/%s/favourites" % key, b"not json")
check(status == 400, "not JSON: 400")
status, _h, _b = ask("POST", "/%s/favourites" % key, b"")
check(status == 413, "empty: 413, as the app's receiver (%d)" % status)
status, _h, _b = ask("POST", "/%s/favourites" % key, b"",
                     length=web.MAX_BODY + 1)
check(status == 413, "over 4 MB: 413 before reading it (%d)" % status)
status, _h, _b = ask("GET", "/%s/favourites" % key)
check(status == 404, "GET on the POST path: 404")
web.close_transfer("ffffffffffffffff")
check(ask("GET", "/" + key)[0] == 200, "closing another key: still open")
web.close_transfer(key)
status, _h, _b = ask("POST", "/%s/favourites" % key, app_payload(sent))
check(status == 404, "after the screen closed: 404 (%d)" % status)

print("== the page's text is escaped")
web._texts = lambda: dict((k, u"<b>\"x\" & y</b>") for k in (
    "title", "text", "button", "other", "install"))
page = web.transfer_page("192.168.1.23", 4323, "ab")
check("<b>" not in page and "&lt;b&gt;&quot;x&quot; &amp; y&lt;/b&gt;"
      in page, "html_escape() on every text")

print("== Settings → Favourites from the phone")
session = harness.Session()
web.lan_address = lambda: None
plugin.open_phone_favourites(session)
check(session.opened and session.opened[-1][0] is plugin.MessageBox,
      "no local network: a message, no screen")
check(web.TRANSFER.key is None, "and no key open")
web.lan_address = lambda: "192.168.1.23"
session = harness.Session()
plugin.open_phone_favourites(session)
cls, args, kw, _cb = session.opened[-1]
check(cls is plugin.VavooQr and args[0].startswith("http://192.168.1.23:")
      and args[0].endswith("/" + web.TRANSFER.key),
      "the QR screen with http://<box>:<port>/<key>: %r" % (args[0],))
screen = harness.make(cls, session, *args, **kw)
harness.run_layout(screen)
picture = screen.picture
check(picture and os.path.exists(picture) and picture in screen.skin,
      "the code drawn and in the skin: %s" % picture)
check(screen["address"].text == args[0], "the address in text too")
plugin.vUtils.is_proxy_ready = lambda: True
screen.tick()
check(screen["status"].text == u"Waiting for the phone...",
      "waiting: %r" % screen["status"].text)
status, _h, _b = ask("POST", "/%s/favourites" % web.TRANSFER.key,
                     app_payload([channel(u"pt7", u"Canal 7")]))
screen.tick()
check(status == 200 and u"1 favourites received (1 new)" in
      screen["status"].text, "what came: %r" % screen["status"].text)
harness.enigma2_close(screen)
check(not os.path.exists(picture), "the picture deleted at the close")
check(web.TRANSFER.key is None, "the key ended at the close")
for theme in ("classic", "prism", "halo", "orbit"):
    for width in (1280, 1920, 2560):
        scale, side = plugin.vavoo_theme.qr_metrics(width, 29)
        skin = plugin.vavoo_theme.qr_screen(width, theme, "/tmp/q.png", side)
        names = sorted(set(
            n for n in __import__("re").findall(r'name="([^"]+)"', skin)))
        if names != ["VavooQr", "address", "hint", "qr", "status", "text",
                     "title"] or side > width * 600 // 1920:
            check(False, "%s %d: %r %d" % (theme, width, names, side))
            break
    else:
        continue
    break
else:
    check(True, "the skin in every theme and size: the widgets the screen "
          "makes, the code inside its box")
server.shutdown()
finish()
