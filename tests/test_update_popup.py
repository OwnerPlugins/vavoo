# -*- coding: utf-8 -*-
"""A DM920 (Gemini 4.2: DreamOS, Python 2) with 1.95 went down as the
plugin opened, as soon as 1.96 was out: the update popup got the
installer's notes as unicode, which DreamOS's eLabel.setText() refuses,
so it failed while Enigma2 built it - after Session.open() had set the
main list aside (pushCurrent(): no screen running) - and the MessageBox
offered instead raised "modal open are allowed only from a screen which
is modal!" in a timer: Enigma2 down, at every opening.

Here: the popup's widgets get bytes on Python 2 (str on 3); a screen
that fails to open leaves the one behind it running (ui_base's
open_dialog(), on a session that does what Enigma2's mytest.py does);
the popup's timer never raises; Yes writes the installer and runs it;
the installer's notes are notes= (1.95 / 1.96 read changelog=: with
nothing found they show "No changelog provided." and work) and ASCII.
Runs on Python 2 too."""
from __future__ import print_function
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness                                  # noqa: E402
from harness import check, finish, make, Session  # noqa: E402
plugin = harness.plugin
vu = plugin.vUtils
REPO = os.path.dirname(HERE)
NATIVE = str       # what a widget takes: bytes on Python 2, text on 3
NOTES = u"- Écran plus rapide\n" * 12

print("== the popup: every widget gets a native string")
popup = make(plugin.UpdatePopup, Session(), u"1.97", NOTES)
labels = dict((name, w) for name, w in popup.widgets.items()
              if isinstance(w, harness.FakeLabel))
check(labels and all(isinstance(w.raw, NATIVE) for w in labels.values()),
      "every label: %r" % dict((n, type(w.raw).__name__)
                               for n, w in labels.items()))
check(u"1.97" in labels["subtitle"].text and
      u"Écran" in labels["changelog"].text,
      "the version and the notes shown: %r / %r" % (
          labels["subtitle"].text, labels["changelog"].text[:30]))
check(u"(1/2" in labels["changelog_label"].text,
      "12 lines: two pages (%r)" % labels["changelog_label"].text)
popup._changelogPageDown()
check(isinstance(labels["changelog"].raw, NATIVE) and
      isinstance(labels["changelog_label"].raw, NATIVE) and
      u"(2/2" in labels["changelog_label"].text,
      "the next page: native too (%r)" % labels["changelog_label"].text)
empty = make(plugin.UpdatePopup, Session(), u"1.97", None)
check(isinstance(empty.widgets["changelog"].raw, NATIVE) and
      empty.widgets["changelog"].text,
      "no notes: 'No changelog provided.' (%r)" %
      empty.widgets["changelog"].text)


class Front(object):
    """The screen in front (the main list)."""


class E2Session(object):
    """What Enigma2's Session (mytest.py) does when a screen opens."""

    def __init__(self):
        self.current_dialog = Front()
        self.dialog_stack = []
        self.in_exec = True
        self.opened = []

    def execBegin(self, first=True, do_show=True):
        assert not self.in_exec
        self.in_exec = True

    def execEnd(self, last=True):
        assert self.in_exec
        self.in_exec = False

    def pushCurrent(self):
        if self.current_dialog is not None:
            self.dialog_stack.append((self.current_dialog, True))
            self.execEnd(last=False)

    def popCurrent(self):
        if self.dialog_stack:
            (self.current_dialog, do_show) = self.dialog_stack.pop()
            self.execBegin(first=False, do_show=do_show)
        else:
            self.current_dialog = None

    def open(self, screen, *args, **kwargs):
        if self.dialog_stack and not self.in_exec:
            raise RuntimeError("modal open are allowed only from a screen "
                               "which is modal!")
        self.pushCurrent()
        dlg = self.current_dialog = screen(self, *args, **kwargs)
        self.execBegin()
        self.opened.append(dlg)
        return dlg

    def openWithCallback(self, callback, screen, *args, **kwargs):
        dlg = self.open(screen, *args, **kwargs)
        dlg.callback = callback
        return dlg


class BrokenPopup(object):
    def __init__(self, session, *args, **kwargs):
        raise TypeError("in method 'eLabel_setText', argument 2 of type "
                        "'std::string const &'")


class FakeBox(object):
    TYPE_YESNO, TYPE_INFO, TYPE_ERROR = 0, 1, 3

    def __init__(self, session, text, type=0, default=True, timeout=0):
        self.text = text


class BrokenBox(FakeBox):
    def __init__(self, session, *args, **kwargs):
        raise TypeError("no box either")


class FakeConsole(object):
    def __init__(self, session, title="", cmdlist=None):
        self.cmdlist = cmdlist


logged = []
real_print = plugin.print
plugin.print = lambda *a, **k: logged.append(" ".join(
    plugin.to_text(x) for x in a))
plugin.trace_error = lambda *a, **k: logged.append(u"TRACE")
vu.trace_error = plugin.trace_error

print("== what Enigma2 does: the popup fails, the next open raises")
s = E2Session()
try:
    s.openWithCallback(None, BrokenPopup)
except TypeError:
    pass
try:
    s.openWithCallback(None, FakeBox, "x")
    raised = None
except RuntimeError as e:
    raised = e
check(raised is not None and not s.in_exec,
      "no screen runs, the MessageBox raises: %r (the DM920's crash)" %
      (raised,))

print("== offer_update(): the popup fails - the MessageBox, nothing raises")
plugin.UpdatePopup = BrokenPopup
plugin.MessageBox = FakeBox
plugin.Console = FakeConsole
s = E2Session()
front = s.current_dialog
content = u"#!/bin/sh\n# é\necho ok\n"
try:
    plugin.offer_update(s, u"1.97", u"- Écran plus rapide", content)
    problem = None
except Exception as e:
    problem = e
box = s.current_dialog
check(problem is None and isinstance(box, FakeBox) and s.in_exec and
      s.dialog_stack == [(front, True)],
      "the MessageBox runs in front of the main list (%r)" % (problem,))
check(isinstance(box.text, NATIVE) and u"1.97" in plugin.to_text(box.text)
      and u"Écran" in plugin.to_text(box.text),
      "its text native, with the version and the notes: %r" %
      plugin.to_text(box.text)[:60])
check(any(u"did not open" in line for line in logged) and
      u"TRACE" in logged, "the popup's error in the log")

print("== Yes: the installer written as it came, run in a Console")
box.callback(True)
console = s.current_dialog
path = "/tmp/vavoo_installer_update.sh"
written = io.open(path, encoding="utf-8").read() \
    if os.path.exists(path) else None
check(written == content, "the installer written (UTF-8): %r" % written)
check(isinstance(console, FakeConsole) and path in console.cmdlist[0],
      "run in a Console: %r" % (getattr(console, "cmdlist", None),))
try:
    os.remove(path)
except OSError:
    pass

print("== the MessageBox fails too: the main list runs again")
plugin.MessageBox = BrokenBox
s = E2Session()
front = s.current_dialog
try:
    plugin.offer_update(s, u"1.97", NOTES, content)
    problem = None
except Exception as e:
    problem = e
check(problem is None and s.in_exec and s.current_dialog is front and
      not s.dialog_stack,
      "no offer, nothing raised, the main list in front (%r)" % (problem,))

print("== open_dialog() puts back only what its own open set aside")
s = E2Session()
s.dialog_stack.append((Front(), True))
s.in_exec = False          # (asked while no screen runs: Enigma2 refuses)
stack = list(s.dialog_stack)
check(plugin.open_dialog(s, None, FakeBox, "x") is False and
      s.dialog_stack == stack and s.in_exec is False,
      "refused by Enigma2: nothing popped")
s = E2Session()
check(plugin.open_dialog(s, None, FakeBox, "x") is True and
      isinstance(s.current_dialog, FakeBox), "a screen that opens: True")

print("== the popup's timer never raises")
real_offer = plugin.offer_update


def boom(*args):
    raise ValueError("offer")


plugin.offer_update = boom
_fn = plugin.MainVavoo._update_popup_go
_tick = plugin.MainVavoo._check_update_popup_tick


class Stopped(object):
    def stop(self):
        pass


class FakeMain(object):
    _update_popup_go = getattr(_fn, "__func__", _fn)
    _check_update_popup_tick = getattr(_tick, "__func__", _tick)

    def __init__(self):
        self._update_popup_timer = Stopped()
        self.session = E2Session()


plugin._update_check_done = True
plugin._update_popup_shown = False
plugin._update_check_result = (u"99.0", NOTES, content)
del logged[:]
try:
    FakeMain()._check_update_popup_tick()
    problem = None
except Exception as e:
    problem = e
check(problem is None and any(u"Popup tick failed" in line
                              for line in logged),
      "an error in the offer: logged, not raised (%r)" % (problem,))
plugin.offer_update = real_offer
plugin._update_popup_shown = False
plugin.UpdatePopup = BrokenPopup
plugin.MessageBox = BrokenBox
try:
    FakeMain()._check_update_popup_tick()
    problem = None
except Exception as e:
    problem = e
check(problem is None, "neither popup opens: nothing raised (%r)" % (problem,))

print("== the installer's notes: notes=, ASCII")
with io.open(os.path.join(REPO, "installer.sh"), encoding="utf-8") as f:
    installer = f.read()
check(all(ord(c) < 128 for c in installer),
      "installer.sh is ASCII (1.95 / 1.96 write it with Python 2's ASCII "
      "codec)")
# (1.95's and 1.96's own search, as they have it)
check(re.search(r'changelog\s*=\s*"(.*?)"', installer,
                re.IGNORECASE | re.DOTALL) is None,
      "1.95 / 1.96 find no changelog in it (their popup then shows 'No "
      "changelog provided.' - bytes - and opens on DreamOS)")
real_get = vu.getUrl
vu.getUrl = lambda url, **k: installer.encode("utf-8")
version, notes, got = vu.check_remote_installer_version()
check(version and version == plugin.__version__ and notes.startswith(u"- ")
      and got == installer,
      "read by this version: v%s, notes %r" % (version, notes[:30]))
vu.getUrl = lambda url, **k: b"version='9.9'\nchangelog=\"- old one\"\n"
check(vu.check_remote_installer_version()[1] == u"- old one",
      "an older installer's changelog= still read")
vu.getUrl = lambda url, **k: b"version='9.9'\n"
check(vu.check_remote_installer_version()[1] == u"",
      "no notes at all: empty")
vu.getUrl = real_get
plugin.print = real_print
finish()
