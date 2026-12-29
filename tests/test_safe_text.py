# -*- coding: utf-8 -*-
"""A translation whose placeholders are broken must not reach "%" /
.format(): the original text is shown instead (safe_text.checked())."""
from __future__ import absolute_import, print_function

import glob
import io
import gettext
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2env  # noqa: E402
from harness import check, finish  # noqa: E402


def same(what, got, wanted):
    check(got == wanted, "%s: %r" % (what, got))



e2env.load_plugin()
from vavoo.safe_text import checked, placeholders  # noqa: E402

same("a good translation is kept",
     checked("Failed: %(failed)d", "Falliti: %(failed)d"),
     "Falliti: %(failed)d")
same("a renamed name", checked("Failed: %(failed)d", "X: %(falliti)d"),
     "Failed: %(failed)d")
same("names may change places", checked("%(a)s %(b)s", "%(b)s %(a)s"),
     "%(b)s %(a)s")
same("%s may not", checked("%s of %d", "%d de %s"), "%s of %d")
same("a lost %s", checked("User %s", "Benutzer"), "User %s")
same("% s", checked("Saved %s", "% S"), "Saved %s")
same("a lone %", checked("Humidity: %s%%", "X: %s%"), "Humidity: %s%%")
same("a lost {}", checked("Found {}", "Trovati"), "Found {}")
same("no placeholder: untouched", checked("Exit", "Esci"), "Esci")

broken = []
base = os.path.join(os.path.dirname(e2env.__file__), os.pardir, "usr", "lib",
                    "enigma2", "python", "Plugins", "Extensions", "vavoo",
                    "locale", "*", "LC_MESSAGES", "vavoo.mo")
files = glob.glob(base)
for path in files:
    with io.open(path, "rb") as f:
        catalog = gettext.GNUTranslations(f)._catalog
    for key, value in catalog.items():
        if isinstance(key, tuple) or not key:
            continue
        if placeholders(checked(key, value)) != placeholders(key):
            if "%" in key or "{" in key:
                broken.append((path, key))
same("languages read", len(files) > 50, True)
same("no broken text left in any language", broken, [])
finish()
