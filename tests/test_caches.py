# -*- coding: utf-8 -*-
"""What is kept instead of done again: the rows' icons (ui_base's
scaled_icon(): the least recently used goes when it is full - it was
emptied whole, and a country of 400 logos decoded them all again), the
logos in Classic through the same cache, and the update check's answer
(an opening within 6 h of a check that got one downloads nothing)."""
from __future__ import print_function
import sys
import time

import e2env                                    # noqa: E402
plugin = e2env.load_plugin()
ui_base = sys.modules["vavoo.ui_base"]

FAILS = [0]
CHECKS = [0]


def check(cond, what):
    CHECKS[0] += 1
    if not cond:
        FAILS[0] += 1
        print("  FAIL: " + what)
    else:
        print("  ok:   " + what)


decoded = []


class PicLoad(object):
    def setPara(self, para):
        self.size = (para[0], para[1])

    def startDecode(self, path, *a):
        self.path = path

    def getData(self):
        decoded.append(self.path)
        return ("pixmap", self.path, self.size)


class AV(object):
    def getFramebufferScale(self):
        return (1, 1)


ui_base.ePicLoad = PicLoad
ui_base.AVSwitch = AV

print("== the icons: the least recently used goes")
real_max = ui_base._ICON_CACHE_MAX
ui_base._ICON_CACHE_MAX = 3
ui_base._icon_cache.clear()
for name in ("a", "b", "c"):
    ui_base.scaled_icon(name, 10, 10)
ui_base.scaled_icon("a", 10, 10)
check(decoded == ["a", "b", "c"], "a cached icon is not decoded again")
ui_base.scaled_icon("d", 10, 10)
check(len(ui_base._icon_cache) == 3 and ("b", 10, 10) not in
      ui_base._icon_cache and ("a", 10, 10) in ui_base._icon_cache,
      "full: the least recently used (b) goes, not all of them")
del decoded[:]
for name in ("a", "c", "d"):
    ui_base.scaled_icon(name, 10, 10)
check(not decoded, "the others are still there")
ui_base._ICON_CACHE_MAX = real_max
ui_base._icon_cache.clear()
check("scaled_icon(icon_path, icon_size[0], icon_size[1])" in
      e2env.source_of("show_list").split("elif using_channel_picon:")[1]
      .split("if not png_data")[0],
      "Classic's logos go through the same cache")

print("== the update check: an answer of under 6 h is used again")
asked = []


def remote():
    asked.append(1)
    return ("9.99", "notes", "content")


plugin.check_remote_installer_version = remote
plugin._update_check_done = False
plugin._update_check_result = None
plugin._update_check_at = 0


def wait_done():
    for _i in range(200):
        if plugin._update_check_done:
            return True
        time.sleep(0.01)
    return False


plugin._start_update_check()
check(wait_done() and asked == [1], "the first opening asks")
plugin._update_popup_shown = True
plugin._start_update_check()
check(asked == [1] and plugin._update_check_done and
      not plugin._update_popup_shown and
      plugin._update_check_result[0] == "9.99",
      "opened again: no download, the answer kept, the popup comes again")
plugin._update_check_at = time.time() - plugin.UPDATE_CHECK_REUSE - 1
plugin._start_update_check()
check(wait_done() and asked == [1, 1], "6 h later: asked again")
plugin.check_remote_installer_version = lambda: (None, None, None)
plugin._update_check_at = 0
plugin._start_update_check()
wait_done()
plugin.check_remote_installer_version = remote
plugin._start_update_check()
check(wait_done() and asked == [1, 1, 1],
      "a check that got no answer is not kept: the next opening asks")

print("\n%d checks, %d failed" % (CHECKS[0], FAILS[0]))
e2env.exit_now(1 if FAILS[0] else 0)
