# -*- coding: utf-8 -*-
"""1.95 read a country's channels from the proxy in-process
(VavooProxy.channel_rows()) instead of over HTTP, and on Python 2
(DreamOS) no country opened: "No channel list from proxy (attempt 3/3)",
"Could not load channels - proxy not responding". This runs that path
with names as the real catalogs have them (accents, other scripts, a
source group whose key is not ASCII), the country as the list row gives
it (UTF-8 bytes on Python 2) and as text, from the saved catalog and
from a downloaded one, and through the channel screen (vavoo.cat()).
Runs on Python 2 too (run_tests.py)."""
from __future__ import print_function
import json
import os
import socket
import sys
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness                                  # noqa: E402
from harness import check, finish, make, Session, V  # noqa: E402
plugin = harness.plugin
vp = plugin.vavoo_proxy
vp.catalog_setting = lambda: "auto"


def entry(cid, name, country, group=None):
    return {"id": u"%d" % cid, "name": name,
            "url": u"https://geil.to/live/play/%d" % cid,
            "country": country, "logo": u"",
            "group": group or country, "epg_id": u""}


CATALOG = [
    entry(1, u"TF1 .b", u"France"), entry(2, u"TF1 .c", u"France"),
    entry(3, u"USHUAÏA TV .c", u"France"),
    entry(4, u"FILMRISE SÉRIES FRANCE .c", u"France"),
    entry(5, u"BEIN SPORTS 1 .b", u"France", u"France ➾ Sport"),
    entry(6, u"BEIN SPORTS 1 .c", u"France", u"France ➾ Sport"),
    entry(7, u"TV MANÁ ARGENTINA .b", u"Arabia"),
    entry(8, u"TV MANÁ ARGENTINA .c", u"Arabia"),
    entry(9, u"الجزيرة .b", u"Arabia"),
    entry(10, u"360 НОВОСТИ .b", u"Russia"),
    entry(11, u"RTP MEMÓRIA .b", u"Portugal"),
    entry(12, u"RTP MEMÓRIA .c", u"Portugal"),
    entry(13, u"RTP 1 .b", u"Portugal"),
]
# (save_catalog() / load_saved_catalog() want 100 at least)
CATALOG += [entry(100 + i, u"CANAL %d" % i, u"Spain") for i in range(100)]


def rows_of(p, country, grouped):
    """(rows, None) or (None, the traceback)."""
    try:
        return p.channel_rows(country, grouped), None
    except Exception:
        return None, traceback.format_exc()


def check_country(p, label):
    for country in (u"France", u"Arabia", u"Portugal", u"Russia"):
        for given in (plugin.to_string(country), plugin.to_text(country)):
            for grouped in (True, False):
                rows, problem = rows_of(p, given, grouped)
                check(problem is None and rows,
                      "%s: %s (%s), grouped=%s: %d rows%s" % (
                          label, country, type(given).__name__, grouped,
                          len(rows or []),
                          "" if problem is None else "\n" + problem))


print("== a downloaded catalog")
p = vp.VavooProxy()
p._install_catalog([dict(c) for c in CATALOG], "geil")
check_country(p, "downloaded")
rows, _p = rows_of(p, plugin.to_string(u"France"), True)
names = sorted(plugin.to_text(r["name"]) for r in rows or [])
check(u"TF1" in names and u"USHUAÏA TV" in names,
      "France's rows, its sources in one: %r" % names)
group = [r for r in rows or [] if plugin.to_text(r["name"]) == u"TF1"]
check(group and plugin.to_text(group[0]["id"]).startswith(u"grp:france:"),
      "the group's id: %r" % (group and group[0]["id"]))
rows, _p = rows_of(p, plugin.to_string(u"Arabia"), True)
mana = [r for r in rows or []
        if plugin.to_text(r["name"]) == u"TV MANÁ ARGENTINA"]
check(mana and "%" in mana[0]["url"] and
      plugin.to_text(mana[0]["id"]) == u"grp:arabia:tv maná argentina",
      "a group whose key is not ASCII: its address quoted: %r" %
      (mana and mana[0]["url"]))

print("== the saved catalog (a box's start, kept when unchanged)")
vp._catalog_digest[0] = None
vp.save_catalog([dict(c) for c in CATALOG], "geil", "auto")
saved = vp.VavooProxy()
saved._download_catalog = lambda setting: ([], "geil")
saved.initialize_proxy(use_saved=True)
check(saved.initialized and len(saved.all_filtered_items) == len(CATALOG),
      "started with the saved catalog (%d)" % len(saved.all_filtered_items))
check_country(saved, "saved")

print("== a group whose key is not ASCII plays, fails, moves on")
grp = vp.make_group_id(u"arabia", vp._group_key(u"TV MANÁ ARGENTINA .b"))
plays = vp.VavooProxy()
plays._install_catalog([dict(c) for c in CATALOG], "geil")
plays._do_resolve_with_retry = (
    lambda url, retries=2, slot=None: u"http://stream/" + url[-1:])
for what, run in (
        ("resolved", lambda: plays.resolve_group_with_retry(grp)),
        ("a failure reported", lambda: plays.report_stream_failure(grp)),
        ("reported again", lambda: plays.report_stream_failure(grp)),
        ("resolved again", lambda: plays.resolve_group_with_retry(grp))):
    try:
        result = run()
        problem = None
    except Exception:
        result, problem = None, traceback.format_exc()
    check(problem is None, "%s: %r%s" % (
        what, result, "" if problem is None else "\n" + problem))

print("== the channel screen")
saved_state = (vp.proxy, plugin.cfg.group_sources)
vp.proxy = saved
for grouped in (True, False):
    plugin.cfg.group_sources = V(grouped)
    pend = harness.Pending().hold()
    screen = make(plugin.vavoo, Session(), plugin.to_string(u"France"),
                  None, None)
    screen._preload_channel_picons = lambda: None
    screen.cat()
    fails = pend.run()
    pend.release()
    shown = [plugin.to_text(r[0][0]) for r in screen.widgets["menulist"].rows]
    check(not fails and u"USHUAÏA TV" in u" ".join(shown) and
          "proxy not responding" not in plugin.to_text(
              screen["name"].text),
          "France opens (Group Sources %s): %d rows %r" % (
              "on" if grouped else "off", len(shown), fails))
print("== channel_rows() fails: the same list over HTTP, the error logged")
asked = []
logged = []


def broken_rows(country, grouped=True):
    raise KeyError(u"\xe1")


saved.channel_rows = broken_rows
real = (plugin.getUrl, plugin.trace_error)
plugin.getUrl = lambda url, **k: asked.append(url) or (
    u'[{"id": "1", "name": "TF1", "country": "France", '
    u'"url": "http://127.0.0.1:4323/vavoo?channel=1", "logo": ""}]')
plugin.trace_error = lambda *a, **k: logged.append(1)
plugin.cfg.group_sources = V(False)
pend = harness.Pending().hold()
screen = make(plugin.vavoo, Session(), plugin.to_string(u"France Sport"),
              None, None)
screen._preload_channel_picons = lambda: None
screen.cat()
fails = pend.run()
pend.release()
shown = [plugin.to_text(r[0][0]) for r in screen.widgets["menulist"].rows]
check(not fails and shown == [u"TF1"] and logged,
      "the list from /channels, the traceback in the log: %r %r" %
      (shown, fails))
check(asked and asked[0].endswith("/channels?country=France%20Sport"
                                  "&grouped=0"),
      "the address as 1.94 asked it: %r" % asked)
(plugin.getUrl, plugin.trace_error) = real
del saved.channel_rows

print("== over HTTP: a group whose key is not ASCII, the country's list")
# (Python 2's parse_qs gives UTF-8 bytes; the catalog's keys are text:
# the bytes id was not found, HTTP 404 - every bouquet entry of a group
# with an accent in its name, and every player with Group Sources on)
plays.get_local_ip = lambda: "127.0.0.1"
plays.refresh_addon_sig_if_needed = lambda force=False: None
vp.proxy = plays
server = vp.ThreadedHTTPServer(("127.0.0.1", 0), vp.VavooHTTPHandler)
serving = threading.Thread(target=server.serve_forever)
serving.daemon = True
serving.start()


def http_get(path):
    """(status, body bytes) of a GET to the test server."""
    s = socket.create_connection(("127.0.0.1", server.server_address[1]),
                                 timeout=10)
    try:
        s.sendall(("GET %s HTTP/1.0\r\nHost: x\r\n\r\n" % path).encode(
            "ascii"))
        data = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
    finally:
        s.close()
    head, _sep, body = data.partition(b"\r\n\r\n")
    try:
        return int(head.split(b" ")[1]), body
    except Exception:
        return head, body


status, _body = http_get("/vavoo?channel=" + vp.url_part(grp))
check(status == 302, "/vavoo?channel=%s: HTTP %r" % (vp.url_part(grp),
                                                     status))
status, body = http_get("/channels?country=Arabia")
listed = json.loads(body.decode("utf-8")) if status == 200 else []
names = [plugin.to_text(r.get("name")) for r in listed]
check(status == 200 and u"TV MANÁ ARGENTINA" in names,
      "/channels?country=Arabia: HTTP %r, %r" % (status, names))
mana = [r for r in listed if plugin.to_text(r.get("name")) ==
        u"TV MANÁ ARGENTINA"]
if mana:
    path = mana[0]["url"].split("4323", 1)[-1]
    path = path[path.index("/vavoo"):]
    status, _body = http_get(path)
    check(status == 302, "...its address (%s): HTTP %r" % (path, status))
status, _body = http_get("/channels?country=" + vp.url_part(u"Arabia"))
check(status == 200, "a quoted country: HTTP %r" % status)
server.shutdown()
server.server_close()
(vp.proxy, plugin.cfg.group_sources) = saved_state
finish()
