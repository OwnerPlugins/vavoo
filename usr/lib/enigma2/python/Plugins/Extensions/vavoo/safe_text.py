# -*- coding: utf-8 -*-
"""A translation that lost or changed a placeholder must not crash the plugin."""
import re

_PLACEHOLDER = re.compile(
    r"%(?:\((\w+)\))?[-#0+ ]*\d*(?:\.\d+)?([a-zA-Z%])|(\{\w*[^{}]*\})")


def placeholders(txt):
    """What the code fills in: %s in their order, %(name)s and {name} in any order."""
    order, names = [], []
    for name, kind, braces in _PLACEHOLDER.findall(txt):
        if kind == "%":
            continue
        if name:
            names.append(name + kind)
        elif braces and braces != "{}":
            names.append(braces)
        else:
            order.append(kind or braces)
    return order, sorted(names)


def _loose(txt):
    """Lone % { } that no longer belong to a placeholder."""
    rest = _PLACEHOLDER.sub("", txt)
    return sum(rest.count(char) for char in "%{}")


def checked(txt, translated):
    """The translation, or the original text when its placeholders are broken."""
    if translated != txt and ("%" in txt or "{" in txt):
        if placeholders(txt) != placeholders(
                translated) or _loose(translated) > _loose(txt):
            return txt
    return translated
