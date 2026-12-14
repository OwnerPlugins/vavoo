# -*- coding: utf-8 -*-
"""What each Vavoo / Geil site answers today, asked with the plugin's
own proxy code (Enigma2 faked, as the tests): its addresses (DNS), the
Vavoo channel index (/live2/index, no token), the Vavoo catalog API
(/mediahubmx-catalog.json, with a token from the ping), a resolve of
one channel (the API's, and an index play address on that site), the
Geil list and resolve per mirror, and the logo hosts. Every Vavoo
domain the plugin or others name: vavoo.to / kool.to (the plugin's),
huhu.to / oha.to / voltop.net / vavoo.net / kool.ws (EasyProxy's
"mirror frontends", 2026-10: two groups of servers).

    python3 tests/probe_sites.py [--quick]

--quick: no API catalog download (only its first page's answer is
known from the error). Prints a table at the end; always exits 0.
Run on GitHub's runners by .github/workflows/probe_sites.yml - a box
somewhere else may be answered differently (HTTP 451 by region). Not
a test (run_tests.py runs test_*.py only)."""
from __future__ import print_function
import os
import re
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import e2env                                    # noqa: E402
import vavoo.vavoo_proxy as vp                  # noqa: E402

VAVOO_DOMAINS = ("vavoo.to", "kool.to", "huhu.to", "oha.to", "voltop.net",
                 "vavoo.net", "kool.ws")
GEIL_DOMAINS = ("geil.to", "geil.app", "geil.win")
PINGS = ("https://www.vavoo.tv/api/app/ping",
         "https://www.vypn.net/api/app/ping")
ROWS = []


def say(text):
    print("PROBE " + text)
    sys.stdout.flush()


def addresses(domain):
    try:
        found = sorted(set(info[4][0] for info in socket.getaddrinfo(
            domain, 443, socket.AF_INET, socket.SOCK_STREAM)))
        return ", ".join(found) or "-"
    except Exception as e:
        return "DNS: %s" % (e.__class__.__name__,)


def host_of(url):
    return vp.site_name(url) if url else "-"


def fresh_proxy():
    vp.CATALOG_FILE = os.path.join(e2env.DATA, "vavoo_catalog.json.gz")
    vp.catalog_setting = lambda: "auto"
    return vp.VavooProxy()


def ping_tokens(p):
    """{ping url: token or None}, each ping asked alone."""
    out = {}
    real = (vp.PING_URL, vp.PING_URL2)
    for url in PINGS:
        vp.PING_URL = vp.PING_URL2 = url
        try:
            out[url] = p._request_addon_sig()
        except Exception as e:
            say("ping %s: %s" % (url, e))
            out[url] = None
        say("ping %s: %s" % (url, "token" if out[url] else "no token"))
    vp.PING_URL, vp.PING_URL2 = real
    return out


def alone(p, domain):
    """Only `domain` for the index and its plays: the proxy goes on to
    the next index site by itself (VAVOO_INDEX_SITES), which would show
    vavoo.to's answer under every domain."""
    site = "https://" + domain
    p.index_sites = [site]
    p.index_site = site
    p._index_play_site = None


def front_page(p, domain):
    """What the site's own page says: where it sends to, or the API
    addresses its web app names ("endpoints")."""
    try:
        r = p.session.get("https://%s/" % domain, timeout=15,
                          allow_redirects=False,
                          headers={"user-agent": "Mozilla/5.0"})
        code = r.status_code
        location = r.headers.get("location") or ""
        text = r.text[:200000] if code == 200 else ""
        r.close()
    except Exception as e:
        return vp.short_error(e)
    if location:
        return "HTTP %s -> %s" % (code, location)
    found = re.search(r'"endpoints"\s*:\s*\[([^\]]*)\]', text)
    if found:
        names = re.findall(r'"([^"]+)"', found.group(1))
        return "HTTP %s, its app's endpoints: %s" % (code, ", ".join(names))
    title = re.search(r"<title>([^<]*)</title>", text, re.I)
    return "HTTP %s%s" % (code, (" " + title.group(1).strip()) if title
                          else "")


def index_of(p, domain):
    alone(p, domain)
    started = time.time()
    channels = p.load_vavoo_index()
    took = time.time() - started
    if channels:
        return channels, "%d ch (%.0f s)" % (len(channels), took)
    return None, p._index_error.replace(domain + " index ", "") or "no list"


def catalog_of(p, domain, sig):
    p.base_sites = ["https://" + domain]
    p.base_site_index = 0
    p._update_endpoints()
    p._site_error = None
    started = time.time()
    try:
        channels = p._load_catalog_site(sig)
    except Exception as e:
        return None, "error %s" % (e,)
    took = time.time() - started
    if channels:
        return channels, "%d ch (%.0f s)" % (len(channels), took)
    return None, p._site_error or "no channels"


def api_resolve(p, domain, channel_url):
    """One API channel resolved on `domain` (the token in use)."""
    if not channel_url:
        return "no API channel to try"
    p.base_sites = ["https://" + domain]
    p.base_site_index = 0
    p._update_endpoints()
    p.catalog_source = "vavoo"
    try:
        stream = p._do_resolve_with_retry(channel_url, 1, slot=None)
    except Exception as e:
        return "error %s" % (e,)
    return ("-> %s" % host_of(stream)) if stream else "no stream"


def index_resolve(p, domain, play_url):
    """An index play address asked on `domain` (its path, this host)."""
    if not play_url:
        return "no index channel to try"
    url = re.sub(r"^https?://[^/]+", "https://" + domain, play_url)
    alone(p, domain)
    stream = p._resolve_vavoo_index(url, 1, cache=False)
    return ("-> %s" % host_of(stream)) if stream else "no stream"


def status_of_get(p, url):
    try:
        r = p.session.get(url, timeout=15, allow_redirects=False,
                          headers={"user-agent": "okhttp/4.11.0"})
        code = r.status_code
        size = r.headers.get("content-length") or "?"
        kind = r.headers.get("content-type") or "?"
        r.close()
        return "HTTP %s (%s, %s bytes)" % (code, kind, size)
    except Exception as e:
        return vp.short_error(e)


def main(argv=None):
    quick = "--quick" in (argv if argv is not None else sys.argv[1:])
    p = fresh_proxy()
    say("start %s (python %s)" % (time.strftime("%Y-%m-%d %H:%M:%S UTC",
                                                time.gmtime()),
                                  sys.version.split()[0]))
    tokens = ping_tokens(p)
    sig = next((t for t in tokens.values() if t), None)
    if sig:
        with p.addon_sig_lock:
            p.addon_sig_data["sig"] = sig
            p.addon_sig_data["ts"] = time.time()

    # --- Vavoo: the index and the API on every domain ---
    index_sample = None
    index_logo = ""
    api_sample = None
    results = {}
    homes = {}
    for domain in VAVOO_DOMAINS:
        ips = addresses(domain)
        say("%s: %s" % (domain, ips))
        if ips.startswith("DNS"):
            results[domain] = [ips, "-", "-"]
            homes[domain] = "-"
            continue
        homes[domain] = front_page(p, domain)
        say("%s home: %s" % (domain, homes[domain]))
        channels, index_text = index_of(p, domain)
        if channels and index_sample is None:
            index_sample = channels[0]
            index_logo = next((c.get("logo") for c in channels
                               if c.get("logo")), "")
        say("%s index: %s" % (domain, index_text))
        if channels:
            hosts = sorted(set(host_of(c.get("url")) for c in channels[:50]))
            index_text += " play@" + ",".join(hosts)
        if quick or not sig:
            api_text = "skipped" if quick else "no token"
        else:
            api_channels, api_text = catalog_of(p, domain, sig)
            if api_channels and api_sample is None:
                api_sample = api_channels[0]
        say("%s catalog API: %s" % (domain, api_text))
        results[domain] = [ips, index_text, api_text]

    play_url = index_sample.get("url") if index_sample else None
    api_url = api_sample.get("url") if api_sample else None
    for domain in VAVOO_DOMAINS:
        if results[domain][0].startswith("DNS"):
            results[domain] += ["-", "-"]
            continue
        a = api_resolve(p, domain, api_url) if sig else "no token"
        i = index_resolve(p, domain, play_url)
        say("%s resolve: API %s; index play %s" % (domain, a, i))
        results[domain] += [a, i]

    # --- Geil: each mirror alone ---
    geil = {}
    for domain in GEIL_DOMAINS:
        ips = addresses(domain)
        if ips.startswith("DNS"):
            geil[domain] = [ips, "-", "-"]
            continue
        say("%s home: %s" % (domain, front_page(p, domain)))
        p.geil_sites = ["https://" + domain]
        p.geil_site_index = 0
        started = time.time()
        channels = p.load_geil_catalog()
        took = time.time() - started
        if channels:
            text = "%d ch (%.0f s)" % (len(channels), took)
            stream = p._resolve_geil_channel(
                channels[0].get("url"), 1, cache=False)
            res = ("-> %s" % host_of(stream)) if stream else "no stream"
        else:
            text = getattr(p, "_geil_error", "") or "no channels"
            res = "-"
        say("%s: %s list %s, resolve %s" % (domain, ips, text, res))
        geil[domain] = [ips, text, res]

    # --- logos ---
    logos = []
    m = re.search(r"/live2/logo/(\d+)\.png", index_logo or "")
    if m:
        for url in ("https://vavoo.to/live2/logo/%s.png" % m.group(1),
                    "https://logo.huhu.to/logo?c=%s.png" % m.group(1),
                    "http://logo.huhu.to/logo?c=%s.png" % m.group(1)):
            logos.append((url, status_of_get(p, url)))

    print("")
    print("=" * 72)
    print("Vavoo sites (%s)" % time.strftime("%Y-%m-%d", time.gmtime()))
    print("ping: " + "; ".join("%s %s" % (host_of(u), "token" if t else
                                          "no token")
                               for u, t in tokens.items()))
    for domain in VAVOO_DOMAINS:
        ips, index_text, api_text, a, i = results[domain]
        print("%-10s | %s" % (domain, ips))
        print("%-10s |   index: %s" % ("", index_text))
        print("%-10s |   catalog API: %s" % ("", api_text))
        print("%-10s |   resolve: API %s; index play %s" % ("", a, i))
        print("%-10s |   home: %s" % ("", homes[domain]))
    print("Geil mirrors")
    for domain in GEIL_DOMAINS:
        ips, text, res = geil[domain]
        print("%-10s | %s | list %s | resolve %s" % (domain, ips, text, res))
    print("Logos")
    for url, text in logos:
        print("  %s: %s" % (url, text))
    print("=" * 72)
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    code = 0
    try:
        code = main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("PROBE failed: %s" % e)
    e2env.exit_now(0)
