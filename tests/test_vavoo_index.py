# -*- coding: utf-8 -*-
"""Vavoo's catalog API (/mediahubmx-catalog.json) answered HTTP 500
"Internal error" on vavoo.to and kool.to, to every token and request, so
"Vavoo/Kool only" had no channels; vavoo.to's channel index
(/live2/index) still answered, with play addresses that need no token
(a 302 to a stream server, another address each time). The proxy falls
back to it: the index's channels in the catalog's shape, their sources
grouped, played (and recorded, and prefetched) without a token, the
address kept for the whole viewing."""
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
vp = plugin.vavoo_proxy
for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
    os.environ.pop(key, None)
try:
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from socketserver import ThreadingMixIn
except ImportError:
    from BaseHTTPServer import BaseHTTPRequestHandler, HTTPServer
    from SocketServer import ThreadingMixIn

SIGS = []
OWN = []
vp.VavooProxy.refresh_addon_sig_if_needed = (
    lambda self, force=False: SIGS.append(1) or "sig")
vp.VavooProxy.own_signature = (
    lambda self, slot, force=False: OWN.append(slot) or "own")

# ---------------------------------------------------------------- the site
STATE = {"api": 500, "index": 200, "index_n": 150, "play": 302}
HITS = {"api": 0, "index": 0, "play": 0}


def index_items(n):
    play = "http://127.0.0.1:%d/a/live2/play3/%%s.m3u8" % SITE_PORT
    items = [{"group": u"Portugal", "logo": u"/live2/logo/%d.png" % i,
              "name": u"CANAL %d (6)" % i, "tvg_id": u"Canal%d.pt" % i,
              "url": play % (1000 + i)} for i in range(n)]
    items += [{"group": u"Germany", "logo": u"", "name": u"ARTE (%s)" % s,
               "tvg_id": u"Arte.de", "url": play % (2000 + j)}
              for j, s in enumerate(("7", "6", "1"))]
    items += [{"group": u"Italy ➾ Sport", "logo": u"", "name": u"SKY (1)",
               "tvg_id": u"", "url": play % 3000},
              {"group": u"Portugal", "name": u"No address"},
              u"not an entry"]
    return items


def api_items():
    return [{"type": "iptv", "ids": {"id": "v%d" % i},
             "name": "Canal %d" % i, "url": "http://vavoo/%d" % i,
             "group": u"Portugal", "logo": ""} for i in range(150)]


class Handler(BaseHTTPRequestHandler):
    def answer(self, code, body=b"", headers=()):
        self.send_response(code)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("content-length") or 0)
        if length:
            self.rfile.read(length)
        HITS["api"] += 1
        if STATE["api"] == 200:
            body = json.dumps({"items": api_items(), "nextCursor": None})
            return self.answer(200, body.encode("utf-8"))
        self.answer(STATE["api"], b'{"error":"Internal error"}')

    def do_GET(self):
        if "/live2/index" in self.path:
            HITS["index"] += 1
            if STATE["index"] != 200:
                return self.answer(STATE["index"], b"no")
            body = json.dumps(index_items(STATE["index_n"]))
            return self.answer(200, body.encode("utf-8"),
                               [("Content-Type", "application/json")])
        if "/live2/play3/" in self.path:
            HITS["play"] += 1
            number = self.path.rsplit("/", 1)[1].split(".")[0]
            if STATE["play"] == 302:
                return self.answer(302, headers=[(
                    "Location", "http://127.0.0.1:%d/stream/%s?t=%d" %
                    (SITE_PORT, number, HITS["play"]))])
            return self.answer(STATE["play"], b"#EXTM3U\n")
        self.answer(404)

    def log_message(self, *args):
        pass


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True


server = Server(("127.0.0.1", 0), Handler)
SITE_PORT = server.server_address[1]
threading.Thread(target=server.serve_forever).start()
SITES = ["http://127.0.0.1:%d/a" % SITE_PORT,
         "http://127.0.0.1:%d/b" % SITE_PORT]


def fresh():
    p = vp.VavooProxy()
    p.base_sites = list(SITES)
    p.base_site_index = 0
    p._update_endpoints()
    p.index_site = SITES[0]
    return p


def reset(**state):
    STATE.update({"api": 500, "index": 200, "index_n": 150, "play": 302})
    STATE.update(state)
    for name in HITS:
        HITS[name] = 0


print("== the catalog API fails: vavoo.to's channel index")
reset()
p = fresh()
items, source = p._download_catalog("vavoo")
check(source == "vavoo" and len(items) == 154,
      "the index's channels, the broken entries left out: %d (%s)" %
      (len(items), source))
check(HITS["api"] >= 2 and HITS["index"] == 1,
      "the API asked first (%d), then the index once (%d)" %
      (HITS["api"], HITS["index"]))
check(vp.catalog_error_text(p.catalog_errors) == "",
      "nothing wrong on the status line: %r" % p.catalog_errors)
by_id = dict((c["id"], c) for c in items)
first = by_id.get("1000") or {}
check(first.get("name") == u"CANAL 0 .c" and first.get("country") ==
      u"Portugal" and first.get("epg_id") == u"Canal0.pt",
      "the id from the address, the source as a tag, the guide id: %r" %
      first)
check(first.get("logo") == "https://vavoo.to/live2/logo/0.png",
      "the logo's address: %r" % first.get("logo"))
names = sorted(c["name"] for c in items if c["country"] == u"Germany")
check(names == [u"ARTE .b", u"ARTE .c", u"ARTE .s"],
      "(1) (6) (7) as .b .c .s: %r" % names)
check(by_id.get("3000", {}).get("country") == u"Italy",
      "the country from the group: %r" % by_id.get("3000"))

p._install_catalog(items, source)
arte = p._group_members("germany", vp._group_key(u"ARTE .s"))
check(len(arte) == 3, "the three ARTE sources are one group: %d" % len(arte))

print("== played without a token, one address for the whole viewing")
del SIGS[:]
url = first["url"]
check(vp._is_vavoo_index_url(url) and not vp._is_vavoo_index_url(
    "http://vavoo/5") and not vp._is_vavoo_index_url(""),
    "the index's play addresses are told apart")
s1 = p.resolve_with_retry(url)
s2 = p.resolve_with_retry(url)
check(s1 and s1.startswith("http://127.0.0.1:%d/stream/1000" % SITE_PORT),
      "the stream server's address: %r" % s1)
check(s2 == s1 and HITS["play"] == 1,
      "asked again: the same address, the site asked once (%d)" %
      HITS["play"])
check(SIGS == [], "no token asked: %r" % SIGS)

vp.proxy = p
proxy_server = vp.ThreadedHTTPServer(("127.0.0.1", 0), vp.VavooHTTPHandler)
threading.Thread(target=proxy_server.serve_forever).start()
PROXY_PORT = proxy_server.server_address[1]


def proxy_get(path):
    s = socket.create_connection(("127.0.0.1", PROXY_PORT), timeout=10)
    s.sendall(("GET %s HTTP/1.0\r\nHost: x\r\n\r\n" % path).encode("ascii"))
    data = b""
    while True:
        chunk = s.recv(4096)
        if not chunk:
            break
        data += chunk
    s.close()
    return data.decode("latin-1")


answer = proxy_get("/vavoo?channel=1000")
check(answer.startswith("HTTP/1.0 302") or answer.startswith("HTTP/1.1 302"),
      "/vavoo answers a redirect: %r" % answer[:40])
check(("Location: " + s1) in answer, "to the same stream address")
group_id = vp.make_group_id("germany", vp._group_key(u"ARTE .s"))
answer = proxy_get("/vavoo?channel=" + group_id)
check(" 302" in answer.split("\r\n", 1)[0] and "/stream/200" in answer,
      "a group plays one of its sources: %r" % answer[:120])
check(SIGS == [], "still no token: %r" % SIGS)

print("== a recording and the zap ahead need no token either")
plays = HITS["play"]
own = p.resolve_own("1000", "rec-1")
check(own and "/stream/1000" in own and own != s1 and OWN == [],
      "the recording gets its own address, no token: %r %r" % (own, OWN))
check(p.resolve_with_retry(url) == s1,
      "the player's address is not touched")
check(p.prefetch("1001") and HITS["play"] == plays + 2,
      "the next channel resolved ahead (%d)" % HITS["play"])
check(p.resolve_with_retry(by_id["1001"]["url"]) and
      HITS["play"] == plays + 2, "and taken from the cache when zapped to")

print("== no token kept alive for a list that plays without one")
check(p.token_required is False and
      vp.status_of(p)["token_required"] is False,
      "the index's list needs no token (/status too)")
check(p.channel_needs_token("1000") is False and
      p.channel_needs_token(group_id) is False,
      "nor a recording of one of its channels, a group's either")
p.addon_sig_data = {"sig": "old", "ts": 0}
del SIGS[:]
check(p._token_monitor_tick() is False and SIGS == [],
      "an old token is not renewed for nothing: %r" % SIGS)
status = plugin.proxy_status_text(dict(vp.status_of(p), ready=True))
check(status == u"✓ Vavoo OK · 154 ch" or plugin.to_text(status) ==
      u"✓ Vavoo OK · 154 ch",
      "the status line: Vavoo, no token complaint: %r" % status)
api = fresh()
api._install_catalog(
    [{"id": "v%d" % i, "name": "Canal %d" % i, "url": "http://vavoo/%d" % i,
      "country": "Portugal", "logo": "", "group": "Portugal",
      "epg_id": ""} for i in range(150)], "vavoo")
api._stop_event.set()   # (its own monitor thread: the tick alone here)
api.addon_sig_data = {"sig": "old", "ts": 0}
del SIGS[:]
check(api.token_required is True and api.channel_needs_token("v1"),
      "the API's list plays through the token")
check(api._token_monitor_tick() is True and SIGS == [1],
      "its old token is renewed: %r" % SIGS)
geil = fresh()
geil._install_catalog(list(api.all_filtered_items), "geil")
check(geil.token_required is False and not geil.channel_needs_token("v1"),
      "Geil's list: no token")
rec_source = harness.e2env.source_of("_Recordings")
check("channel_needs_token" in rec_source,
      "a recording keeps its own token alive only where it is needed")

print("== a play address that answers itself, or not at all")
reset(play=200)
check(p.resolve_with_retry(by_id["1002"]["url"]) == by_id["1002"]["url"],
      "a 200: the address itself")
reset(play=404)
check(p.resolve_with_retry(by_id["1003"]["url"]) is None,
      "a 404: nothing to play")

print("== the API answering again comes first")
reset(api=200)
p = fresh()
items, source = p._download_catalog("vavoo")
check(len(items) == 150 and items[0]["id"] == "v0" and HITS["index"] == 0,
      "the API's catalog, the index not asked (%d, %d)" %
      (len(items), HITS["index"]))

print("== the index fails too: the API's error on the status line")
reset(index=500)
p = fresh()
items, source = p._download_catalog("vavoo")
check(items == [] and vp.catalog_error_text(p.catalog_errors) ==
      "Vavoo: HTTP 500", "no channels, %r" %
      vp.catalog_error_text(p.catalog_errors))
check("index HTTP 500" in p._index_error,
      "why the index failed is kept: %r" % p._index_error)
reset(index_n=50)
p = fresh()
items, source = p._download_catalog("vavoo")
check(items == [] and "only" in p._index_error,
      "an index of a few channels is not taken: %r" % p._index_error)

proxy_server.shutdown()
server.shutdown()
finish()
