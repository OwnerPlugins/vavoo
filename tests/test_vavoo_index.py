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
STATE = {"api": 500, "index": 200, "index_n": 150, "play": 302,
         "down": None, "down_code": 503}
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

    def site_down(self):
        """The site of this request (/a, /b) answers STATE's down_code."""
        if STATE["down"] and self.path.split("/")[1] == STATE["down"]:
            self.answer(STATE["down_code"], b"down")
            return True
        return False

    def do_POST(self):
        length = int(self.headers.get("content-length") or 0)
        if length:
            self.rfile.read(length)
        HITS["api"] += 1
        if self.site_down():
            return
        if "mediahubmx-resolve" in self.path:
            body = json.dumps([{"url": "http://127.0.0.1:%d/stream/api%s" %
                                (SITE_PORT, self.path.split("/")[1])}])
            return self.answer(200, body.encode("utf-8"))
        if STATE["api"] == 200:
            body = json.dumps({"items": api_items(), "nextCursor": None})
            return self.answer(200, body.encode("utf-8"))
        self.answer(STATE["api"], b'{"error":"Internal error"}')

    def do_GET(self):
        if "/live2/" in self.path and self.site_down():
            HITS["index" if "/live2/index" in self.path else "play"] += 1
            return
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
    # (never the real sites: the fake ones only)
    p.index_sites = list(SITES)
    return p


def reset(**state):
    STATE.update({"api": 500, "index": 200, "index_n": 150, "play": 302,
                  "down": None, "down_code": 503})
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

print("== the sites: vavoo.to, then the same list on other servers")
check(list(vp.BASE_SITES) == ["https://vavoo.to", "https://kool.to",
                              "https://vavoo.net"],
      "the catalog API: vavoo.to, kool.to, vavoo.net: %r" % vp.BASE_SITES)
check(list(vp.VAVOO_INDEX_SITES) == ["https://vavoo.to", "https://vavoo.net",
                                     "https://voltop.net"],
      "the channel index: vavoo.to, vavoo.net, voltop.net: %r" %
      vp.VAVOO_INDEX_SITES)
check(vp.VavooProxy().index_sites == list(vp.VAVOO_INDEX_SITES),
      "a new proxy starts on them")

print("== the index from the next site when the first fails")
reset(down="a", down_code=503)
p = fresh()
items, source = p._download_catalog("vavoo")
check(len(items) == 154 and p.index_site == SITES[1] and
      p._index_error == "",
      "/a answers 503: the list from /b (%d), /b in use: %r" %
      (len(items), p.index_site))
check(HITS["index"] == 2, "each site asked once (%d)" % HITS["index"])
reset(down="b", down_code=503)
items, source = p._download_catalog("vavoo")
check(len(items) == 154 and p.index_site == SITES[0],
      "/b fails next time: back to /a: %r" % p.index_site)
reset(index=500)
p = fresh()
items, source = p._download_catalog("vavoo")
check(items == [] and p._index_error.count("index HTTP 500") == 2,
      "both fail: both in the error: %r" % p._index_error)

print("== a play address that fails plays from the next site")
reset()
p = fresh()
items, source = p._download_catalog("vavoo")
p._install_catalog(items, source)
by_id = dict((c["id"], c) for c in items)
url_a = by_id["1010"]["url"]
check(url_a.startswith(SITES[0] + "/"), "the index's address: %r" % url_a)
reset(down="a", down_code=503)
got = p.resolve_with_retry(url_a)
check(got and "/stream/1010" in got and HITS["play"] == 2,
      "/a answers 503: resolved through /b (%r, %d asked)" %
      (got, HITS["play"]))
check(p.resolve_with_retry(url_a) == got and HITS["play"] == 2,
      "kept under the address as the index gave it")
check(p._index_play_site == SITES[1].rstrip("/"),
      "/b goes first from now on: %r" % p._index_play_site)
p.resolve_with_retry(by_id["1011"]["url"])
check(HITS["play"] == 3, "the next channel: straight to /b (%d asked)" %
      HITS["play"])
check(p._index_play_site == SITES[1].rstrip("/"),
      "/b playing first keeps it first (it is not the address's own): %r"
      % p._index_play_site)
p.resolve_with_retry(by_id["1014"]["url"])
check(HITS["play"] == 4, "and the channel after it: straight to /b too "
      "(%d asked)" % HITS["play"])
reset(down="b", down_code=503)
got = p.resolve_with_retry(by_id["1012"]["url"])
check(got and "/stream/1012" in got and p._index_play_site is None,
      "/b fails then, /a plays: no site preferred any more (%r)" %
      p._index_play_site)
reset(play=404)
check(p.resolve_with_retry(by_id["1013"]["url"]) is None and
      HITS["play"] == 2, "every site 404: nothing to play, each asked "
      "once (%d)" % HITS["play"])
dead = socket.socket()
dead.bind(("127.0.0.1", 0))
DEAD = "http://127.0.0.1:%d/x" % dead.getsockname()[1]
dead.close()
reset()
q = fresh()
q.index_sites = [DEAD, SITES[1]]
got = q.resolve_with_retry(DEAD + "/live2/play3/1020.m3u8")
check(got and "/stream/1020" in got,
      "a site that refuses the connection: the next one: %r" % got)
check(q._index_play_site == SITES[1],
      "...which goes first from now on: %r" % q._index_play_site)
z = fresh()
z.index_sites = [DEAD, SITES[1]]
check([u for _s, u in z._index_play_candidates(
    "https://vavoo.to/live2/play3/7.m3u8")] == [
    "https://vavoo.to/live2/play3/7.m3u8", DEAD + "/live2/play3/7.m3u8",
    SITES[1] + "/live2/play3/7.m3u8"],
    "an address of another host: as it is first, then each site's")
r = vp.VavooProxy()
check([u for _s, u in r._index_play_candidates(
    "https://vavoo.to/live2/play3/7.m3u8")] == [
    "https://vavoo.to/live2/play3/7.m3u8",
    "https://vavoo.net/live2/play3/7.m3u8",
    "https://voltop.net/live2/play3/7.m3u8"],
    "the real sites: vavoo.to, then vavoo.net, voltop.net")

print("== Vavoo's API: a server error goes to the next site")
reset(down="a", down_code=500)
p = fresh()
p.catalog_source = "vavoo"
got = p._do_resolve_with_retry("http://vavoo/7", 2)
check(got and got.endswith("/stream/apib") and p.base_site_index == 1,
      "/a answers 500: resolved on /b, /b in use (%r)" % got)
reset(down="b", down_code=404)
check(p._do_resolve_with_retry("http://vavoo/8", 2) is None and
      p.base_site_index == 1,
      "a 404 is the request's, not the site's: no switch")

proxy_server.shutdown()
server.shutdown()
finish()
