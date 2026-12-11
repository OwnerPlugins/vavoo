# -*- coding: utf-8 -*-
"""Enigma2 reads every bouquet and the whole service list again on each
reload, on the GUI thread: seconds on a DM920. An export asked for two
or three in a row (bouquets.tv, the bouquet, its guide) and every exit
of the plugin did one more, for nothing. One reload waits at a time
now (vUtils.ReloadBouquets(): a later call only moves it on), and the
exit leaves it to the writes."""
from __future__ import print_function
import io
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness                                  # noqa: E402
from harness import check, finish, make, Session  # noqa: E402
plugin = harness.plugin
vu = plugin.vUtils
bm = sys.modules["vavoo.bouquet_manager"]
enigma = sys.modules["enigma"]
internet = sys.modules["twisted.internet"]


class DB(object):
    reloads = []

    @classmethod
    def getInstance(cls):
        return cls()

    def reloadBouquets(self):
        DB.reloads.append("bouquets")

    def reloadServicelist(self):
        pass


class Reactor(object):
    """Twisted's reactor as Enigma2 runs it: callLater / callFromThread
    kept, run by hand."""

    def __init__(self, running=True):
        self.running = running
        self.later = []
        self.from_thread = []

    def callLater(self, seconds, fn, *a):
        self.later.append((seconds, fn, a))

    def callFromThread(self, fn, *a):
        self.from_thread.append((fn, a))

    def run_later(self):
        calls, self.later = self.later, []
        for _s, fn, a in calls:
            fn(*a)

    def run_from_thread(self):
        calls, self.from_thread = self.from_thread, []
        for fn, a in calls:
            fn(*a)


clock = [1000.0]
vu.time = lambda: clock[0]
enigma.eDVBDB = DB
real_reactor = getattr(internet, "reactor", None)


def fresh(running=True):
    r = Reactor(running)
    internet.reactor = r
    vu._reload_state["pending"] = False
    vu._reload_state["due"] = 0.0
    del DB.reloads[:]
    return r


def in_thread(fn, *a):
    t = threading.Thread(target=fn, args=a)
    t.start()
    t.join()


print("== one reload for the writes one after the other")
r = fresh()
vu.ReloadBouquets(3000)
vu.ReloadBouquets(500)
vu.ReloadBouquets()
check(len(r.later) == 1 and abs(r.later[0][0] - 3.0) < 0.01,
      "three calls: one reload waits, 3 s ahead")
check(not DB.reloads, "...nothing reloaded yet")
clock[0] += 3.0
r.run_later()
check(DB.reloads == ["bouquets"], "its time: one reload")
check(not vu._reload_state["pending"], "...and none waits any more")

print("== a later call moves it on")
r = fresh()
vu.ReloadBouquets(500)
clock[0] += 0.2
vu.ReloadBouquets(3000)
check(len(r.later) == 1, "the second call adds no reload")
clock[0] += 0.3
r.run_later()
check(not DB.reloads and len(r.later) == 1 and
      abs(r.later[0][0] - 2.7) < 0.01,
      "the first time came: it waits the 2.7 s left")
clock[0] += 2.7
r.run_later()
check(DB.reloads == ["bouquets"], "then one reload")

print("== from an export's thread: on the GUI thread")
r = fresh()
in_thread(vu.ReloadBouquets, 3000)
in_thread(vu.ReloadBouquets, 500)
check(not DB.reloads and len(r.from_thread) == 1 and not r.later,
      "two calls from threads: handed to the GUI thread once, "
      "nothing reloaded there")
r.run_from_thread()
check(len(r.later) == 1, "...where it waits")
clock[0] += 3.0
r.run_later()
check(DB.reloads == ["bouquets"], "...then one reload")
in_thread(vu.ReloadBouquets, 500)
check(len(r.from_thread) == 1, "after it, a new call waits again")

print("== now, stale, no reactor")
r = fresh()
vu.ReloadBouquets(3000)
vu.ReloadBouquets(0)
check(DB.reloads == ["bouquets"], "delay 0 on the GUI thread: at once")
r.run_later()
check(DB.reloads == ["bouquets"], "...and the one that waited is dropped")
r = fresh()
vu._reload_state["pending"] = True
vu._reload_state["due"] = clock[0] - 120
vu.ReloadBouquets(500)
check(len(r.later) == 1,
      "one that should have gone off 2 min ago (lost): a new one waits")
r = fresh()
vu.ReloadBouquets(500)
clock[0] -= 3600
r.run_later()
check(DB.reloads == ["bouquets"],
      "the clock went back an hour: reloaded, not an hour later")
fresh(running=False)
in_thread(vu.ReloadBouquets, 500)
check(DB.reloads == ["bouquets"],
      "no reactor running (not Enigma2): from a thread, at once")
fresh(running=False)
vu.ReloadBouquets(500)
check(vu._reload_timer is not None and vu._reload_state["pending"],
      "no reactor on the GUI thread: an eTimer, kept")

print("== the exit reloads nothing")
fresh()
plugin.eDVBDB = DB
main = make(plugin.MainVavoo, Session())
del DB.reloads[:]
main.closex()
check(not DB.reloads, "MainVavoo.closex(): no bouquet reload")
check(not vu._reload_state["pending"], "...and none asked for")

print("== every bouquet write asks for one")
tmp = tempfile.mkdtemp(prefix="vavoo_reload_")
with io.open(os.path.join(tmp, "bouquets.tv"), "w", encoding="utf-8") as f:
    f.write(u'#NAME Bouquets (TV)\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM '
            u'BOUQUET "userbouquet.vavoo_italy.tv" ORDER BY bouquet\n')
asked = []
real_reload, real_path = bm.ReloadBouquets, bm.ENIGMA_PATH
bm.ReloadBouquets = lambda delay=500: asked.append(delay)
bm.ENIGMA_PATH = tmp
check(bm.reorganize_all_bouquets_position("top") and asked,
      "Settings' list position (bouquets.tv written again)")
del asked[:]
bm._add_to_main_bouquet("userbouquet.vavoo_france.tv", "tv", "bottom")
check(asked, "an export's line in bouquets.tv")
bm.ReloadBouquets, bm.ENIGMA_PATH = real_reload, real_path

internet.reactor = real_reactor
finish()
