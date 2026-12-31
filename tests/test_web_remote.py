# -*- coding: utf-8 -*-
"""The remote in the phone's browser (2.00): vavoo_web's /remote/<key>
through the proxy's real handler, the screens' side from ui_guide
(register_web_remote()), Settings' rows. Off: 404; the key kept and
renewed; only from the home network; every change a POST with the
remote's header; nothing that needs the PIN listed or played; the
page puts every text in with textContent."""
from __future__ import print_function
import json
import os
import re
import socket
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness                                  # noqa: E402
from harness import V, check, finish            # noqa: E402
plugin = harness.plugin
store = harness.store
vp = plugin.vavoo_proxy
web = plugin.vavoo_web
vt = web.vavoo_theme
vu = plugin.vUtils
for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
    os.environ.pop(key, None)


def row(cid, name, country, category=u"", logo=u""):
    return {"id": cid, "name": name, "country": country,
            "url": web.proxy_channel_url(cid), "logo": logo,
            "category": category, "epg_id": u""}


ROWS = {
    u"Portugal": [row(u"pt1", u"RTP 1", u"Portugal", u"Geral",
                      u"https://logo/rtp1.png"),
                  row(u"pt2", u"SIC Notícias", u"Portugal", u"Notícias",
                      u"javascript:alert(1)"),
                  row(u"pt3", u"<img src=x onerror=alert(1)>", u"Portugal"),
                  row(u"pt9", u"Hustler TV", u"Portugal", u"XXX")],
    u"Italy": [row(u"it1", u"RAI 1", u"Italy")],
    u"Albania": [row(u"al1", u"Top Channel", u"Albania")],
}
BY_ID = dict((r["id"], dict(r, group=r["country"] + u" ➾ " + r["category"]))
             for rows in ROWS.values() for r in rows)

p = vp.VavooProxy()
p.countries_list = [u"Portugal", u"Italy", u"Albania"]
p.initialized = True
p.refresh_addon_sig_if_needed = lambda force=False: None
p.channel_rows = lambda country, grouped=True: [
    dict(r) for r in ROWS.get(country, [])]
p.country_counts = lambda grouped=True: dict(
    (c.lower(), len(r)) for c, r in ROWS.items())
p._channel_candidates = lambda cid: [BY_ID[cid]] if cid in BY_ID else []
vp.proxy = p
server = vp.ThreadedHTTPServer(("127.0.0.1", 0), vp.VavooHTTPHandler)
t = threading.Thread(target=server.serve_forever)
t.daemon = True
t.start()
PORT = server.server_address[1]

GUI = []


class Reactor(object):
    def callFromThread(self, fn, *a, **k):
        GUI.append((fn, a, k))

    def callLater(self, _delay, fn, *a, **k):
        GUI.append((fn, a, k))


harness.patch("reactor", Reactor())


def run_gui():
    while GUI:
        fn, a, k = GUI.pop(0)
        fn(*a, **k)


def ask(method, path, body=None, remote=True):
    """(status, body: JSON when it is, else text)."""
    s = socket.create_connection(("127.0.0.1", PORT), timeout=20)
    try:
        head = "%s %s HTTP/1.0\r\nHost: box\r\n" % (method, path)
        data = b""
        if method == "POST":
            data = json.dumps(body or {}).encode("utf-8")
            head += "Content-Type: application/json\r\n"
            head += "Content-Length: %d\r\n" % len(data)
            if remote:
                head += "X-Vavoo-Remote: 1\r\n"
        s.sendall(head.encode("ascii") + b"\r\n" + data)
        answer = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            answer += chunk
    finally:
        s.close()
    head, _sep, rest = answer.partition(b"\r\n\r\n")
    status = int(head.split(b" ", 2)[1])
    try:
        return status, json.loads(rest.decode("utf-8"))
    except ValueError:
        return status, rest.decode("utf-8", "replace")


plugin.cfg.web_remote = V(False)
plugin.cfg.group_sources = V(True)
plugin._in_standby = lambda: False
plugin.register_web_remote()
key = web.remote_key()
api = "/remote/%s/api/" % key

print("== off, the key, the address")
check(ask("GET", "/remote/" + key)[0] == 404, "off: the page is a 404")
check(ask("GET", api + "favourites")[0] == 404, "off: the API too")
plugin.cfg.web_remote = V(True)
status, page = ask("GET", "/remote/" + key)
check(status == 200 and "/*TEXTS*/" not in page and
      u'"favourites": "Favourites"' in page,
      "on: the page, its texts put in (%d)" % status)
check(ask("GET", "/remote/" + "0" * 16)[0] == 404 and
      ask("GET", "/remote")[0] == 404 and
      ask("GET", "/remote/%s/other" % key)[0] == 404,
      "another key / no key / another path: 404")
check(len(key) == 16 and web.remote_key() == key,
      "the key is kept (%s)" % key)
with open(os.path.join(store.DATA_DIR, "vavoo_web.json")) as f:
    check(json.load(f).get("remote_key") == key, "in vavoo_web.json")
check("vavoo_web.json" in store.RESET_FILES, "which the factory reset takes")

print("== only from the home network")
for address, private in [("127.0.0.1", True), ("10.1.2.3", True),
                         ("172.16.0.9", True), ("172.31.255.1", True),
                         ("172.32.0.1", False), ("192.168.1.5", True),
                         ("169.254.3.3", True), ("8.8.8.8", False),
                         ("100.64.0.1", False), ("::1", True),
                         ("::ffff:192.168.0.2", True),
                         ("::ffff:1.2.3.4", False), ("fd00::1", True),
                         ("fe80::1", True), ("2001:db8::1", False),
                         ("", False), ("999.1.1.1", False)]:
    if web.is_private_address(address) != private:
        check(False, "is_private_address(%r) should be %r"
              % (address, private))
        break
else:
    check(True, "is_private_address(): loopback, 10/8, 172.16/12, "
          "192.168/16, link-local, IPv6 local; not the internet")
for path in ("/remote/" + key, api + "favourites"):
    answer = web.handle(web.Request("GET", path, {}, "8.8.8.8"), p, 4323)
    if answer is None or answer.status != 403:
        check(False, "a request from the internet: %r" % (
            answer and answer.status))
        break
else:
    check(True, "a request from the internet: 403")
answer = web.handle(web.Request("POST", "/%s/favourites" % (
    web.open_transfer()), {}, "8.8.8.8", b"{}"), p, 4323)
check(answer is not None and answer.status == 403,
      "the phone's favourites too")
web.close_transfer()

print("== the lists")
store.set_pin("")           # (the harness sets one)
store.set_hidden_countries([u"Albania"])
status, data = ask("GET", api + "countries")
names = [c["name"] for c in data.get("countries", [])]
check(status == 200 and names == [u"Portugal", u"Italy"] and
      data["countries"][0]["count"] == 4,
      "countries: the shown ones, with counts: %r" % names)
status, data = ask("GET", api + "channels?country=Portugal")
chans = data.get("channels", [])
check(status == 200 and [c["name"] for c in chans] ==
      [u"RTP 1", u"SIC Notícias", u"<img src=x onerror=alert(1)>",
       u"Hustler TV"], "a country's channels (no PIN yet): %r"
      % [c["name"] for c in chans])
check(chans[0]["logo"] == u"https://logo/rtp1.png" and chans[1]["logo"] == u""
      and chans[0]["code"] == u"pt" and chans[0]["category"] == u"Geral",
      "logos only http(s) (no javascript:), the code and category")
check(ask("GET", api + "channels?country=Albania")[0] == 404 and
      ask("GET", api + "channels?country=Nowhere")[0] == 404,
      "a hidden or unknown country: 404")
status, data = ask("GET", api + "search?q=" + "rai")
check(status == 200 and [c["name"] for c in data["channels"]] == [u"RAI 1"],
      "search: %r" % data)
status, data = ask("GET", api + "search?q=r")
check(status == 200 and data.get("short") and not data["channels"],
      "one letter: nothing (two at least)")
status, data = ask("GET", api + "search?q=" + "top")
check(status == 200 and not data["channels"],
      "a hidden country is not searched")

print("== the PIN")
store.set_hidden_countries([])
store.set_pin("1234")
store.set_locked_countries([u"Italy"])
store.unlock()
status, data = ask("GET", api + "countries")
check([c["name"] for c in data["countries"]] == [u"Portugal", u"Albania"],
      "a locked country is not listed, also while the box is unlocked")
status, data = ask("GET", api + "channels?country=Portugal")
check([c["name"] for c in data["channels"]] ==
      [u"RTP 1", u"SIC Notícias", u"<img src=x onerror=alert(1)>"],
      "the adult channel left out")
check(ask("GET", api + "channels?country=Italy")[0] == 404,
      "a locked country's channels: 404")
check(not ask("GET", api + "search?q=rai")[1]["channels"] and
      not ask("GET", api + "search?q=hustler")[1]["channels"],
      "nor found by the search")

print("== favourites")
for entry in store.load_favourites():
    store.remove_favourite(entry["url"])
store.add_favourite(u"RTP 1", web.proxy_channel_url(u"pt1"), u"Portugal",
                    u"pt")
store.add_favourite(u"RAI 1", web.proxy_channel_url(u"it1"), u"Italy", u"it")
store.set_folder(web.proxy_channel_url(u"pt1"), u"Tudo")
status, data = ask("GET", api + "favourites")
check(status == 200 and [(c["name"], c["folder"], c["fav"])
                         for c in data["channels"]] ==
      [(u"RTP 1", u"Tudo", True)],
      "the favourites, with folders, no locked one: %r" % data)
check(ask("POST", api + "fav", {"url": web.proxy_channel_url(u"pt2"),
                                 "on": True}, remote=False)[0] == 403,
      "a POST without the remote's header: 403 (a page elsewhere)")
status, data = ask("POST", api + "fav", {"url": web.proxy_channel_url(u"pt2"),
                                          "name": u"SIC Notícias",
                                          "on": True})
favs = store.load_favourites()
check(status == 200 and data == {"ok": True, "fav": True} and
      favs[-1]["name"] == u"SIC Notícias" and
      favs[-1]["country_name"] == u"Portugal" and
      favs[-1]["country_code"] == u"pt",
      "★ adds it at the end, with its country: %r" % (data,))
status, data = ask("POST", api + "fav", {"url": web.proxy_channel_url(u"pt2"),
                                          "on": False})
check(status == 200 and not data["fav"] and
      not store.is_favourite(web.proxy_channel_url(u"pt2")), "★ again: removed")
check(ask("POST", api + "fav", {"url": web.proxy_channel_url(u"pt9"),
                                 "on": True})[0] == 403,
      "a locked channel cannot be added")
check(ask("POST", api + "fav", {"url": u"http://evil/x", "on": True})[0]
      == 404, "an address that is no channel: 404")

print("== play, stop, zap")
played = []
plugin.play_reminder = lambda session, timer: played.append(timer)
plugin.REMINDERS.session = harness.Session()
status, data = ask("POST", api + "play", {"url": web.proxy_channel_url(u"pt2"),
                                           "name": u"SIC Notícias"})
check(status == 200 and data == {"ok": True} and not played and GUI,
      "play: answered at once, the work for the GUI thread (%r %r)"
      % (status, data))
run_gui()
check(played and played[0]["url"] ==
      "http://127.0.0.1:4323/vavoo?channel=pt2" and
      played[0]["country"] == u"Portugal" and
      played[0]["country_code"] == u"pt" and
      played[0]["name"] == u"SIC Notícias",
      "a reminder's watch-it with the channel: %r" % (played[:1],))
del played[:]
check(ask("POST", api + "play", {"url": web.proxy_channel_url(u"it1"),
                                  "name": u"News"})[0] == 403 and
      ask("POST", api + "play", {"url": web.proxy_channel_url(u"pt9")})[0]
      == 403, "a locked country's / adult channel: 403, whatever its name")
check(ask("POST", api + "play", {"url": web.proxy_channel_url(u"zz")})[0]
      == 404, "unknown: 404")
plugin._in_standby = lambda: True
plugin.register_web_remote()
check(ask("POST", api + "play", {"url": web.proxy_channel_url(u"pt1")})[0]
      == 409, "in standby: 409")
plugin._in_standby = lambda: False
plugin.register_web_remote()
check(ask("POST", api + "play", {"url": "x"}, remote=True)[0] == 404 and
      not GUI, "nothing sent for a refused one")


class FakePlayer(object):
    _closed = False
    name = u"RTP 1"
    url = web.proxy_channel_url(u"pt1")

    def __init__(self):
        self.did = []

    def cancel(self):
        self.did.append("cancel")

    def nextitem(self):
        self.did.append("next")

    def previousitem(self):
        self.did.append("previous")


status, data = ask("GET", api + "state")
check(status == 200 and data == {"playing": None, "standby": False},
      "state: nothing plays")
check(ask("POST", api + "stop")[1] == {"ok": False} and
      ask("POST", api + "zap", {"step": 1})[1] == {"ok": False},
      "stop / zap with nothing playing: ok false")
player = FakePlayer()
plugin.ACTIVE["player"] = player
status, data = ask("GET", api + "state")
check(data["playing"] == {"name": u"RTP 1", "url": player.url,
                          "where": "player"}, "state: the player's channel")
ask("POST", api + "zap", {"step": 1})
ask("POST", api + "zap", {"step": -1})
ask("POST", api + "zap", {"step": "x"})
ask("POST", api + "stop")
run_gui()
check(player.did == ["next", "previous", "next", "cancel"],
      "CH+ / CH- / stop in the player: %r" % player.did)
plugin.ACTIVE["player"] = None

print("== alerts, timers, recordings")
alerts = []
plugin.add_alert = lambda session, text, record=False, on_done=None: \
    alerts.append((text, record))
status, data = ask("POST", api + "alert", {"text": u"  Benfica   Porto ",
                                            "record": True})
run_gui()
check(status == 200 and data["text"] == u"Benfica Porto" and
      alerts == [(u"Benfica Porto", True)], "an alert: %r" % alerts)
check(ask("POST", api + "alert", {"text": u"a"})[0] == 400,
      "one letter: 400")
rule = store.add_rule(store.RULE_ALERT, u"Benfica")
locked_rule = store.add_rule(store.RULE_SERIES, u"Telegiornale",
                             store.KIND_RECORD, web.proxy_channel_url(u"it1"),
                             u"RAI 1", u"Italy", u"it")
store.add_timer(store.KIND_RECORD, web.proxy_channel_url(u"pt1"), u"RTP 1",
                u"Jornal", 2000000000, 2000003600, u"Portugal", u"pt")
store.add_timer(store.KIND_REMIND, web.proxy_channel_url(u"it1"), u"RAI 1",
                u"TG1", 2000000000, 2000003600, u"Italy", u"it")
RECS = [{"path": "/media/hdd/movie/rtp.ts", "title": u"Jornal",
         "name": u"RTP 1", "country": u"Portugal", "start": 1900000000,
         "duration": 1800},
        {"path": "/media/hdd/movie/rai.ts", "title": u"TG1",
         "name": u"RAI 1", "country": u"Italy", "start": 1900000000,
         "duration": 600}]
deleted = []
plugin.vavoo_record.list_recordings = lambda folder, active=None: [
    dict(r) for r in RECS]
plugin.vavoo_record.delete_recording = lambda path: deleted.append(path)
status, data = ask("GET", api + "recordings")
check(status == 200 and [r["id"] for r in data["rules"]] == [rule["id"]]
      and [x["title"] for x in data["timers"]] == [u"Jornal"] and
      [(r["id"], r["minutes"]) for r in data["recordings"]] ==
      [(u"rtp.ts", 30)],
      "recordings: none that needs the PIN: %r" % data)
check(ask("POST", api + "delete", {"kind": "rule", "id": locked_rule["id"]})[0]
      == 404 and len(store.load_rules()) == 2, "a locked rule stays")
check(ask("POST", api + "delete", {"kind": "rule", "id": rule["id"]})[1]
      == {"ok": True} and len(store.load_rules()) == 1, "a rule deleted")
timer = data["timers"][0]
check(ask("POST", api + "delete", {"kind": "timer", "id": timer["id"]})[1]
      == {"ok": True} and [x["title"] for x in store.load_timers()] ==
      [u"TG1"], "a timer deleted")
check(ask("POST", api + "delete", {"kind": "recording",
                                   "id": u"rai.ts"})[0] == 404 and
      ask("POST", api + "delete", {"kind": "recording",
                                   "id": u"../../etc/passwd"})[0] == 404 and
      not deleted, "a locked recording, or a path: not deleted")
check(ask("POST", api + "delete", {"kind": "recording", "id": u"rtp.ts"})[1]
      == {"ok": True} and deleted == ["/media/hdd/movie/rtp.ts"],
      "a recording by its name in the folder")

print("== On now (the guides in memory only)")
store.set_pin("")
plugin.guide_country_names = lambda max_count=3: [(u"Portugal", u"pt"),
                                                  (u"Italy", u"it")]
vu.peek_epg_guide = lambda code: object() if code == "pt" else None
now = __import__("time").time()


def fake_now_next(name, code, channel_id=None):
    if name == u"RTP 1":
        return "ok", (now - 600, now + 1200, u"Futebol: Benfica - Porto",
                      u"", u"Desporto / Futebol"), None
    if name == u"SIC Notícias":
        return "ok", (now - 60, now + 60, u"Jornal", u"", u"Notícias"), None
    return "no_programme", None, None


vu.lookup_now_next = fake_now_next
status, data = ask("GET", api + "onnow")
check(status == 200 and [(c["name"], c["theme"]) for c in data["channels"]]
      == [(u"RTP 1", u"sport"), (u"SIC Notícias", u"news")] and
      data["missing"] == [u"Italy"] and
      data["themes"] == {u"sport": 1, u"news": 1},
      "what is on now, by theme; a guide not in memory named: %r" % data)
status, data = ask("GET", api + "onnow?theme=sport")
check([c["name"] for c in data["channels"]] == [u"RTP 1"] and
      data["channels"][0]["now"]["title"] == u"Futebol: Benfica - Porto",
      "one theme")

print("== the page")
with open(os.path.join(os.path.dirname(web.__file__), "web",
                       "remote.html")) as f:
    source = f.read()
check("innerHTML" not in source and "insertAdjacentHTML" not in source and
      "eval(" not in source and "document.write" not in source,
      "the page never puts text in as HTML")
used = set(re.findall(r'\b(?:t|fmt)\("([a-z_]+)"', source))
used |= {"favourites", "countries", "search", "onnow", "recordings", "sport",
         "movies", "series", "news", "kids", "docs", "remind", "record"}
texts = web._remote_texts()
check(used <= set(texts), "every text the page asks for is translated: "
      "missing %r" % sorted(used - set(texts)))
real_texts = web._remote_texts
web._remote_texts = lambda: {"title": u"</script><script>alert(1)</script>"}
page = web.remote_page()
check("</script><script>alert(1)" not in page,
      "a text cannot end the script block")
web._remote_texts = real_texts

print("== the page in the box's theme")
check(not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba\(", source),
      "the page writes no colour of its own (all from the theme)")
prism = vt.web_look("prism")
check([prism[k] for k in ("bg", "sel", "sel2", "card", "title", "star",
                          "r-row", "r-tile", "r-btn", "r-pill")] ==
      ["#1a0c2c", "#8b3fd9", "#c2449c", "rgba(38,20,61,0.9)", "#f0e0ff",
       "#ffc94f", "14px", "10px", "12px", "20px"],
      "Prism: the page's colours and corners of before")
value_re = re.compile(r"^(#[0-9a-f]{6}|rgba\(\d{1,3},\d{1,3},\d{1,3},"
                      r"0?\.\d+\)|\d+px)$")
bad = [(theme, name, value) for theme in vt.THEMES
       for name, value in sorted(vt.web_look(theme).items())
       if not value_re.match(value)]
check(not bad and sorted(vt.web_look("halo")) == sorted(prism),
      "every theme: the same variables, colours and sizes only: %r" % bad)
css = [vt.web_css(theme, "/remote/%s/" % key, "2.00")
       for theme in vt.THEMES]
check(all("<" not in c and c.count("{") == c.count("}") and
          all(ord(ch) < 128 for ch in c) for c in css),
      "web_css(): no tag, whole blocks, ASCII")
pages = {}
for theme in vt.THEMES:
    plugin.cfg.theme = V(theme)
    pages[theme] = ask("GET", "/remote/" + key)[1]
for theme in vt.THEMES:
    look, page = vt.web_look(theme), pages[theme]
    base = "/remote/%s/look/%s/" % (key, theme)
    modern = theme != "classic"
    if not ("--bg:%s;" % look["bg"] in page and "--sel:%s;" % look["sel"]
            in page and '"theme-color" content="%s"' % look["bg"] in page
            and "/*LOOK*/" not in page and "{{" not in page):
        check(False, "%s: its colours in the page" % theme)
    elif modern != (base + "regular?v=" in page and base + "bold?v=" in page
                    and "--bgimg:url(\"%sbg?v=" % base in page):
        check(False, "%s: its fonts and background %s" % (
            theme, "asked for" if modern else "left out"))
    elif not modern and ("@font-face" in page or "/look/" in page):
        check(False, "Classic asks for no font nor picture")
else:
    check(True, "each theme's page: its colours, Prism / Halo / Orbit their "
          "fonts and background, Classic the phone's font and no picture")
plugin.cfg.theme = V("pink")
check(u"--bg:#1a0c2c;" in web.remote_page(), "an unknown theme: Prism")
web.set_actions(theme=lambda: 1 / 0)
check(u"--bg:#1a0c2c;" in web.remote_page() and
      u"background:#1a0c2c;" in web.transfer_page("192.168.1.2", 4323,
                                                  "a" * 16),
      "the theme not known (the hook fails): Prism")
plugin.register_web_remote()
plugin.cfg.theme = V("halo")
transfer = web.transfer_page("192.168.1.2", 4323, "a" * 16)
check("#0b1226" in transfer and "#1f9ab8" in transfer and
      "#7c4dff" not in transfer,
      "favourites from the phone: the page in the theme's colours")


def ask_raw(path):
    """(status, Content-Type, body bytes)."""
    s = socket.create_connection(("127.0.0.1", PORT), timeout=20)
    try:
        s.sendall(("GET %s HTTP/1.0\r\nHost: box\r\n\r\n" % path)
                  .encode("ascii"))
        answer = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            answer += chunk
    finally:
        s.close()
    head, _sep, rest = answer.partition(b"\r\n\r\n")
    status = int(head.split(b" ", 2)[1])
    kind = re.search(br"(?im)^content-type:\s*(\S+)", head)
    return status, kind.group(1).decode("ascii") if kind else "", rest


look_base = "/remote/%s/look/" % key
for theme in vt.MODERN_THEMES:
    files = vt.web_files(theme)
    for part, kind in (("regular", "font/ttf"), ("bold", "font/ttf"),
                       ("bg", "image/jpeg")):
        with open(files[part], "rb") as f:
            want = f.read()
        if ask_raw(look_base + theme + "/" + part + "?v=2.00") != (
                200, kind, want):
            check(False, "look/%s/%s: the file" % (theme, part))
            break
    else:
        continue
    break
else:
    check(True, "look/<theme>/<part>: each theme's two fonts and "
          "background, as they are")
answer = web.handle(web.Request("GET", look_base + "halo/bg", {},
                                "192.168.1.5"), p, 4323)
check(answer.headers.get("Cache-Control") == "private, max-age=604800",
      "kept by the phone for a week (the page asks with ?v=<version>)")
refused = [path for path in (
    look_base + "classic/regular", look_base + "../regular",
    look_base + "halo/x", look_base + "halo/regular/x", look_base + "halo",
    look_base + "HALO/bold", "/remote/%s/look/halo/bg" % ("0" * 16))
    if ask_raw(path)[0] != 404]
check(not refused, "anything else under look/: 404 (%r)" % refused)
answer = web.handle(web.Request("GET", look_base + "halo/bg", {},
                                "8.8.8.8"), p, 4323)
check(answer is not None and answer.status == 403,
      "look/ from the internet: 403")
plugin.cfg.web_remote = V(False)
check(ask_raw(look_base + "halo/bg")[0] == 404, "look/ with the remote off: 404")
plugin.cfg.web_remote = V(True)
plugin.cfg.theme = V("prism")

print("== a new key; Settings")
old = key
session = harness.Session()
vu.is_proxy_ready = lambda: True
web.lan_address = lambda: "192.168.1.23"
plugin.open_remote_qr(session)
cls, args, kw, _cb = session.opened[-1]
check(cls is plugin.VavooQr and args[0] ==
      "http://192.168.1.23:4323/remote/" + old,
      "Show the remote's QR code: %r" % (args[0],))
screen = harness.make(cls, session, *args, **kw)
harness.run_layout(screen)
check(u"Ready" in screen["status"].text, "its status: %r"
      % screen["status"].text)
first_picture = screen.picture
screen.renew()
new = web.remote_key()
check(new != old and screen["address"].text.endswith("/remote/" + new) and
      screen.picture != first_picture and not os.path.exists(first_picture),
      "GREEN: a new key, a new picture, the old one deleted")
status_old, status_new = ask("GET", "/remote/" + old)[0], \
    ask("GET", "/remote/" + new)[0]
check(status_old == 404 and status_new == 200,
      "the old address stops working (%d, %d)" % (status_old, status_new))
harness.enigma2_close(screen)
check("web_remote" in plugin.BACKUP_SETTINGS, "the setting in the backup")
server.shutdown()
finish()
