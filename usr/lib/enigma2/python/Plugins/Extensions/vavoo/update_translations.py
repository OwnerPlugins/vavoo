#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
##############################################################################
Generic Translation Management Script for Enigma2 Plugins
Created by: Lululla

ONE FILE FOR ALL PLUGINS: copy it unchanged into the plugin folder. What is
different in a plugin goes into locale/translate_config.json (optional):

    {
        "languages": ["en", "it", "de"],      replaces the default list
        "protected_names": ["My Plugin"],     never translated
        "source_lang": "en"                   language of the strings in the code
    }

Usage (from the plugin folder, or with the manual GitHub workflow):
    python3 update_translations.py                      # translates with Google
    TRANSLATE_ONLINE=0 python3 update_translations.py   # catalogs only

* locale/overrides/<lang>.po: translations corrected by hand, they always win.
* A translation that damages %s, %d, {name}... is never saved: the string
  stays in English, because a damaged one crashes the plugin.
* Without GNU gettext the built-in Python functions are used.
##############################################################################
"""

from os import makedirs, walk, remove, replace, listdir, environ
from os.path import dirname, abspath, basename, join, exists, isdir
import ast
import json
import hashlib
import random
import re
import shutil
import struct
import subprocess
import time
from xml.etree import ElementTree as ET
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


# ============================================================
# PLUGIN CONFIGURATION
# ============================================================

PLUGIN_DIR = dirname(abspath(__file__))
PLUGIN_NAME = basename(PLUGIN_DIR)

LOCALE_DIR = join(PLUGIN_DIR, "locale")

init_file = join(PLUGIN_DIR, "__init__.py")
if exists(init_file):
    try:
        with open(init_file, "r", encoding="utf-8") as f:
            content = f.read()
        match = re.search(
            r"""^\s*(?:PluginLanguageDomain|PLUGIN_DOMAIN)\s*=\s*["']([^"']+)["']""",
            content,
            re.MULTILINE,
        )
        # Work in the folder the plugin really reads (some use res/locale).
        path_match = re.search(
            r"""^\s*PluginLanguagePath\s*=\s*["'](?:Extensions|SystemPlugins)/[^/"']+/([^"'{}]+)["']""",
            content,
            re.MULTILINE,
        )
        if path_match:
            LOCALE_DIR = join(PLUGIN_DIR, *path_match.group(1).split("/"))
        if match:
            PLUGIN_NAME = match.group(1)
            print("Detected PluginLanguageDomain = '{}'".format(PLUGIN_NAME))
        else:
            print(
                "__init__.py has no PluginLanguageDomain; using '{}'".format(PLUGIN_NAME))
    except Exception as exc:
        print(
            "Warning reading __init__.py: {}; using '{}'".format(
                exc, PLUGIN_NAME))
else:
    print("__init__.py not found; using folder name '{}'".format(PLUGIN_NAME))

POT_FILE = join(LOCALE_DIR, "{}.pot".format(PLUGIN_NAME))
CONFIG_FILE = join(LOCALE_DIR, "translate_config.json")


def _load_config():
    if not exists(CONFIG_FILE):
        return {}
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        return loaded if isinstance(loaded, dict) else {}
    except Exception as exc:
        print("ERROR reading {}: {}".format(CONFIG_FILE, exc))
        return {}


CONFIG = _load_config()


# ============================================================
# GOOGLE TRANSLATE CONFIGURATION
# ============================================================

TRANSLATE_API_URL = "https://translate.googleapis.com/translate_a/single"
# The strings in the code are English. "auto" made Google guess the language of
# single words, often wrongly.
SOURCE_LANG = (environ.get("TRANSLATE_SOURCE_LANG") or
               CONFIG.get("source_lang") or "en")
REQUEST_TIMEOUT = int(environ.get("TRANSLATE_TIMEOUT", "15"))
MAX_CHARS_PER_REQUEST = 2000
BATCH_CHARS = int(environ.get("TRANSLATE_BATCH_CHARS", "1500"))
ONLINE = environ.get("TRANSLATE_ONLINE", "1").strip().lower() not in (
    "", "0", "no", "false", "off")
# After this many requests in a row failed (all retries used), stop asking.
MAX_FAILED_REQUESTS = 2
MIN_REQUEST_INTERVAL = float(environ.get("TRANSLATE_MIN_INTERVAL", "2.0"))
MAX_RETRIES = int(environ.get("TRANSLATE_MAX_RETRIES", "5"))
RETRY_BACKOFF_BASE = float(environ.get("TRANSLATE_BACKOFF_BASE", "5"))
MAX_RETRY_WAIT = float(environ.get("TRANSLATE_MAX_RETRY_WAIT", "120"))
CACHE_SAVE_EVERY = int(environ.get("TRANSLATE_CACHE_SAVE_EVERY", "20"))

CACHE_FILE = join(PLUGIN_DIR, "translation_cache.json")
ENABLE_LOGGING = True
DEBUG = True

# Product and service names: Google made "Prognose Eins" out of "Foreca One".
PROTECTED_NAMES = [
    "Foreca One", "Foreca", "HeadE2", "OpenATV", "OpenPLi", "Enigma2",
    "enigma2", "TMDB", "OAWeather", "PayPal", "Ko-fi", "InfoBar", "EPG",
    "PVR", "Lululla",
] + [name for name in CONFIG.get("protected_names", []) if name]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "en-US,en;q=0.5",
}


# ============================================================
# CACHE AND RATE LIMIT STATE
# ============================================================

_translation_cache = {}
_cache_hits = 0
_cache_misses = 0
_cache_dirty = False
_cache_pending = 0
_last_request_time = 0.0
_failed_requests = 0


def _log(message):
    if ENABLE_LOGGING and DEBUG:
        print("[Translate][{}] {}".format(time.strftime("%H:%M:%S"), message))


def _to_unicode(text):
    if text is None:
        return ""
    if isinstance(text, str):
        return text
    if isinstance(text, bytes):
        return text.decode("utf-8", errors="replace")
    return str(text)


def _clean_whitespace(text):
    return re.sub(r"[ \t]+", " ", _to_unicode(text)).strip()


def _is_arabic_char(char):
    code = ord(char)
    return (
        0x0600 <= code <= 0x06FF
        or 0x0750 <= code <= 0x077F
        or 0x08A0 <= code <= 0x08FF
        or 0xFB50 <= code <= 0xFDFF
        or 0xFE70 <= code <= 0xFEFF
    )


def _is_text_arabic(text):
    letters = [c for c in _to_unicode(text) if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if _is_arabic_char(c)) / \
        float(len(letters)) >= 0.6


def _get_cache_key(text, target_lang):
    raw = "{}:{}".format(target_lang.lower(), text).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def _cache_translation(text, target_lang, translated):
    global _cache_dirty, _cache_pending
    _translation_cache[_get_cache_key(text, target_lang)] = translated
    _cache_dirty = True
    _cache_pending += 1
    if _cache_pending >= max(1, CACHE_SAVE_EVERY):
        save_cache_to_disk()
    return translated


def _get_cached_translation(text, target_lang):
    global _cache_hits, _cache_misses
    key = _get_cache_key(text, target_lang)
    if key in _translation_cache:
        _cache_hits += 1
        return _translation_cache[key]
    _cache_misses += 1
    return None


def _drop_cached_translation(text, target_lang):
    global _cache_dirty
    if _translation_cache.pop(
            _get_cache_key(
                text,
                target_lang),
            None) is not None:
        _cache_dirty = True


def save_cache_to_disk():
    global _cache_dirty, _cache_pending
    if not _cache_dirty:
        return
    try:
        makedirs(dirname(CACHE_FILE), exist_ok=True)
        temporary_file = CACHE_FILE + ".tmp"
        with open(temporary_file, "w", encoding="utf-8") as f:
            json.dump(_translation_cache, f, ensure_ascii=False, indent=2)
        # Atomic replacement avoids leaving a partially written cache.
        replace(temporary_file, CACHE_FILE)
        _cache_dirty = False
        _cache_pending = 0
        _log("Cache saved ({} entries)".format(len(_translation_cache)))
    except Exception as exc:
        _log("Error saving cache: {}".format(exc))


def load_cache_from_disk():
    global _translation_cache
    if not exists(CACHE_FILE):
        _translation_cache = {}
        return
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        _translation_cache = loaded if isinstance(loaded, dict) else {}
        _log("Cache loaded ({} entries)".format(len(_translation_cache)))
    except Exception as exc:
        _log("Error loading cache: {}".format(exc))
        _translation_cache = {}


# ============================================================
# PLACEHOLDER PROTECTION
# ============================================================

# %(name)s, %%, %s, %d, %.1f ... and every {...} group, {} included.
_PLACEHOLDER_REGEX = re.compile(
    r"%\([a-zA-Z_][a-zA-Z0-9_]*\)[-+0#]*\d*(?:\.\d+)?[diouxXeEfFgGcrs]"
    r"|%%|%[-+0#]*\d*(?:\.\d+)?[diouxXeEfFgGcrs]"
    r"|\{[^{}]*\}")


# Adjacent placeholders ("%d%%") travel as one token.
_PROTECTED_REGEX = re.compile(
    "(?:" + _PLACEHOLDER_REGEX.pattern + "|" + "|".join(
        r"\b{}\b".format(re.escape(name))
        for name in sorted(PROTECTED_NAMES, key=len, reverse=True)) + ")+")


def _protect_placeholders(text):
    """Replace every placeholder with a token; return (text, placeholders)."""
    placeholders = []

    def _token(match):
        placeholders.append(match.group(0))
        return "__PH_{}__".format(len(placeholders) - 1)

    return _PROTECTED_REGEX.sub(_token, text or ""), placeholders


def _restore_placeholders(text, placeholders):
    """Put the placeholders back, accepting tokens with altered spacing/case."""
    def _value(match):
        index = int(match.group(1))
        return placeholders[index] if index < len(
            placeholders) else match.group(0)

    if not placeholders:
        return text
    return re.sub(r"_+\s*PH\s*_+\s*(\d+)\s*_+", _value,
                  text, flags=re.IGNORECASE)


def _placeholders_ok(source, translated):
    """True when the translation can be formatted exactly like the source.

    Named groups may be reordered; positional ones (%s, %d, {}) may not,
    because their values would end up in the wrong place.
    """
    def _split(text):
        found = [p for p in _PLACEHOLDER_REGEX.findall(text) if p != "%%"]
        named = sorted(p for p in found if re.match(r"%\(|\{\w", p))
        return named, [p for p in found if not re.match(r"%\(|\{\w", p)]

    if _split(source) != _split(translated):
        return False
    # Leftover tokens, or a stray %/brace that would break the formatting.
    rest = _PLACEHOLDER_REGEX.sub("", translated)
    if re.search(r"_+\s*(?:PH|CSH|PYPH)\s*_*\s*\d", rest, re.IGNORECASE):
        return False
    source_rest = _PLACEHOLDER_REGEX.sub("", source)
    kinds = "".join(p[0] for p in _PLACEHOLDER_REGEX.findall(source))
    risky = ("%" if "%" in kinds else "") + ("{}" if "{" in kinds else "")
    return all(rest.count(c) == source_rest.count(c) for c in risky)


# ============================================================
# RATE LIMITING AND TRANSLATION
# ============================================================

def _wait_for_rate_limit():
    global _last_request_time
    elapsed = time.monotonic() - _last_request_time
    wait_for = MIN_REQUEST_INTERVAL - elapsed
    if wait_for > 0:
        time.sleep(wait_for)
    _last_request_time = time.monotonic()


def _retry_delay(error, attempt):
    delay = min(RETRY_BACKOFF_BASE * (2 ** attempt), MAX_RETRY_WAIT)
    try:
        retry_after = error.headers.get("Retry-After")
        if retry_after:
            delay = max(delay, float(retry_after))
    except (AttributeError, TypeError, ValueError):
        pass
    return min(delay + random.uniform(0, min(1.0, delay * 0.1)), MAX_RETRY_WAIT)


def _google_request(text, target_lang):
    """Ask Google; retry temporary failures. None when there is no answer."""
    global _failed_requests
    if _failed_requests >= MAX_FAILED_REQUESTS:
        return None

    params = {
        "client": "gtx",
        "sl": SOURCE_LANG,
        "tl": target_lang,
        "dt": "t",
        "q": text,
    }
    url = "{}?{}".format(TRANSLATE_API_URL, urlencode(params))
    request = Request(url, headers=HEADERS)

    for attempt in range(MAX_RETRIES + 1):
        try:
            _wait_for_rate_limit()
            with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                data = json.loads(response.read().decode("utf-8"))
            _failed_requests = 0
            translated = ""
            if isinstance(data, list) and data and isinstance(data[0], list):
                translated = "".join(
                    item[0] for item in data[0]
                    if isinstance(item, list) and item and item[0]
                )
            return _clean_whitespace(translated) or None

        except HTTPError as exc:
            if not (exc.code == 429 or 500 <= exc.code < 600):
                _log("HTTP error {}: {}".format(exc.code, exc.reason))
                break
            reason, delay = "HTTP {}".format(
                exc.code), _retry_delay(exc, attempt)
        except (URLError, TimeoutError, OSError) as exc:
            reason = "Connection error ({})".format(exc)
            delay = min(RETRY_BACKOFF_BASE * (2 ** attempt), MAX_RETRY_WAIT)
        except Exception as exc:
            _log("Invalid translation response: {}".format(exc))
            return None

        if attempt < MAX_RETRIES:
            _log("{}: retry {}/{} in {:.1f}s".format(
                reason, attempt + 1, MAX_RETRIES, delay))
            time.sleep(delay)

    _failed_requests += 1
    if _failed_requests >= MAX_FAILED_REQUESTS:
        print("Google does not answer: the missing strings stay in English. "
              "Run the script again later, the cache keeps what is done.")
    return None


def _accept_translation(source, answer, placeholders, target_lang):
    """Placeholders put back and checked; None when the answer is unusable."""
    restored = _restore_placeholders(answer, placeholders).strip()
    if (not _placeholders_ok(source, restored) or
            any(restored.count(p) < placeholders.count(p)
                for p in placeholders)):
        print("  [REJECTED, placeholders damaged] {}: {!r} -> {!r}".format(
            target_lang, source[:80], restored[:80]))
        return None
    return restored


def translate_many(texts, target_lang):
    """Translate a list of strings; None for each one without a good result.

    One-line strings travel together, one per line. When the answer has a
    different number of lines they are sent one by one, so a translation can
    never end up on the wrong string.
    """
    target_lang = target_lang.lower()
    results = [None] * len(texts)
    if target_lang.split("_")[0] == SOURCE_LANG:
        return results

    prepared = {}
    single, batches, size = [], [[]], 0
    for index, text in enumerate(texts):
        source = _to_unicode(text).strip()
        protected, placeholders = _protect_placeholders(source)
        # Nothing to translate: only placeholders, names and symbols.
        if not re.search(r"[^\W\d_]", re.sub(r"__PH_\d+__", "", protected)):
            continue
        if _is_text_arabic(source):
            continue
        prepared[index] = (source, protected, placeholders)

        cached = _get_cached_translation(protected, target_lang)
        if cached is not None:
            results[index] = _accept_translation(
                source, cached, placeholders, target_lang)
            if results[index] is not None:
                continue
            # Damaged entry saved by an old run: drop it and ask again.
            _drop_cached_translation(protected, target_lang)
        if not ONLINE:
            continue
        # Do not silently truncate: the translation would be incomplete.
        if len(protected) > MAX_CHARS_PER_REQUEST:
            _log("Text too long, left in English: {!r}".format(source[:40]))
        elif "\n" in protected or len(protected) > BATCH_CHARS:
            single.append(index)
        else:
            if size + len(protected) + 1 > BATCH_CHARS:
                batches.append([])
                size = 0
            batches[-1].append(index)
            size += len(protected) + 1

    def _store(index, answer):
        source, protected, placeholders = prepared[index]
        restored = _accept_translation(
            source, answer, placeholders, target_lang)
        if restored is None:
            return False
        results[index] = restored
        _cache_translation(protected, target_lang, answer.strip())
        return True

    for batch in batches:
        if len(batch) < 2:
            single.extend(batch)
            continue
        answer = _google_request(
            "\n".join(prepared[i][1] for i in batch), target_lang)
        if answer is None:
            continue
        lines = answer.split("\n")
        if len(lines) != len(batch):
            _log("{} lines came back as {}: one by one".format(
                len(batch), len(lines)))
            single.extend(batch)
            continue
        # A damaged line gets a second chance alone.
        single.extend(i for i, line in zip(batch, lines)
                      if not line.strip() or not _store(i, line))

    for index in single:
        answer = _google_request(prepared[index][1], target_lang)
        if answer:
            _store(index, answer)
    return results


# ============================================================
# GETTEXT PO FILE PARSING
# ============================================================

def _parse_po_entries(text):
    """Parse gettext entries, including escaped and multiline msgid/msgstr."""
    entries = []
    current = []
    for line in text.splitlines():
        if not line.strip():
            if current:
                entries.append(current)
                current = []
        else:
            current.append(line)
    if current:
        entries.append(current)
    return entries


def _read_po_field(lines, field_name):
    """Return (decoded value, next index) for a PO field."""
    prefix = field_name + " "
    index = next((i for i, line in enumerate(lines)
                 if line.startswith(prefix)), None)
    if index is None:
        return None, None

    value_parts = []
    try:
        value_parts.append(ast.literal_eval(lines[index][len(prefix):]))
        i = index + 1
        while i < len(lines) and lines[i].startswith('"'):
            value_parts.append(ast.literal_eval(lines[i]))
            i += 1
        return "".join(value_parts), i
    except (SyntaxError, ValueError):
        return None, None


def _replace_po_field(lines, field_name, new_value):
    """Replace a field and its continuation lines, retaining other entry data."""
    prefix = field_name + " "
    index = next((i for i, line in enumerate(lines)
                 if line.startswith(prefix)), None)
    if index is None:
        return lines

    end = index + 1
    while end < len(lines) and lines[end].startswith('"'):
        end += 1

    encoded = json.dumps(new_value, ensure_ascii=False)
    return lines[:index] + [prefix + encoded] + lines[end:]


# Common commands. Google translates single words without context: "Save" became
# "Ahorrar" (save money), "Back" "Dos" (the body), "Exit" "Ausfahrt" (motorway).
# Used only for strings still to translate; locale/overrides wins over it.
GLOSSARY_LANGS = "it de fr es pt nl pl cs ru uk tr".split()
GLOSSARY = {
    "Back":
        "Indietro|Zurück|Retour|Atrás|Voltar|Terug|Wstecz|Zpět|Назад|Назад|Geri",
    "Cancel":
        "Annulla|Abbrechen|Annuler|Cancelar|Cancelar|Annuleren|Anuluj|Zrušit|Отмена|Скасувати|İptal",
    "Exit":
        "Esci|Beenden|Quitter|Salir|Sair|Afsluiten|Wyjdź|Ukončit|Выход|Вихід|Çıkış",
    "Save":
        "Salva|Speichern|Enregistrer|Guardar|Guardar|Opslaan|Zapisz|Uložit|Сохранить|Зберегти|Kaydet",
    "Close":
        "Chiudi|Schließen|Fermer|Cerrar|Fechar|Sluiten|Zamknij|Zavřít|Закрыть|Закрити|Kapat",
    "Open":
        "Apri|Öffnen|Ouvrir|Abrir|Abrir|Openen|Otwórz|Otevřít|Открыть|Відкрити|Aç",
    "Search":
        "Cerca|Suchen|Rechercher|Buscar|Pesquisar|Zoeken|Szukaj|Hledat|Поиск|Пошук|Ara",
    "Play":
        "Riproduci|Abspielen|Lire|Reproducir|Reproduzir|Afspelen|Odtwórz|Přehrát|Воспроизвести|Відтворити|Oynat",
    "Delete":
        "Elimina|Löschen|Supprimer|Eliminar|Eliminar|Verwijderen|Usuń|Smazat|Удалить|Видалити|Sil",
    "Edit":
        "Modifica|Bearbeiten|Modifier|Editar|Editar|Bewerken|Edytuj|Upravit|Изменить|Змінити|Düzenle",
    "Restart":
        "Riavvia|Neustart|Redémarrer|Reiniciar|Reiniciar|Herstarten|Uruchom ponownie|Restartovat|Перезапустить|Перезапустити|Yeniden başlat",
    "Setup":
        "Impostazioni|Einstellungen|Configuration|Configuración|Configuração|Instellingen|Ustawienia|Nastavení|Настройки|Налаштування|Ayarlar",
    "About":
        "Informazioni|Über|À propos|Acerca de|Sobre|Over|O programie|O aplikaci|О программе|Про програму|Hakkında",
    "Console":
        "Console|Konsole|Console|Consola|Consola|Console|Konsola|Konzole|Консоль|Консоль|Konsol",
    "Player":
        "Lettore|Player|Lecteur|Reproductor|Leitor|Speler|Odtwarzacz|Přehrávač|Плеер|Плеєр|Oynatıcı",
    "Trailer":
        "Trailer|Trailer|Bande-annonce|Tráiler|Trailer|Trailer|Zwiastun|Trailer|Трейлер|Трейлер|Fragman",
    "Bouquet":
        "Bouquet|Bouquet|Bouquet|Bouquet|Bouquet|Boeket|Bukiet|Buket|Букет|Букет|Buket",
    "Catchup":
        "Catch-up|Catch-up|Catch-up|Catch-up|Catch-up|Catch-up|Catch-up|Catch-up|Catch-up|Catch-up|Catch-up",
    "Live":
        "Diretta|Live|En direct|En directo|Ao vivo|Live|Na żywo|Živě|Прямой эфир|Наживо|Canlı",
    "Log":
        "Log|Protokoll|Journal|Registro|Registo|Logboek|Dziennik|Protokol|Журнал|Журнал|Günlük",
    "Script":
        "Script|Skript|Script|Script|Script|Script|Skrypt|Skript|Скрипт|Скрипт|Betik",
    "Running":
        "In esecuzione|Läuft|En cours|En ejecución|Em execução|Actief|Działa|Spuštěno|Работает|Працює|Çalışıyor",
    "Showers":
        "Rovesci|Schauer|Averses|Chubascos|Aguaceiros|Buien|Przelotne opady|Přeháňky|Ливни|Зливи|Sağanak yağış",
}


def _glossary(text, lang_code):
    if text not in GLOSSARY or lang_code not in GLOSSARY_LANGS:
        return None
    return GLOSSARY[text].split("|")[GLOSSARY_LANGS.index(lang_code)]


def _is_fuzzy(lines):
    return any(line.startswith("#,") and "fuzzy" in line for line in lines)


def _clear_fuzzy(lines):
    lines = [ln for ln in lines if ln.strip() != "#, fuzzy" and
             not ln.startswith("#|")]
    return [ln.replace(", fuzzy", "") if ln.startswith("#,") else ln
            for ln in lines]


def _is_plural(lines):
    return any(line.startswith("msgid_plural ") for line in lines)


def _same_blanks(msgid, translated):
    """Same leading/trailing blanks and newlines as the msgid."""
    text = msgid.strip()
    start = msgid.index(text)
    return msgid[:start] + translated.strip() + msgid[start + len(text):]


def _write_entries(po_file, entries):
    with open(po_file, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join("\n".join(entry) for entry in entries) + "\n")


def auto_translate_po_file(po_file, target_lang, translate=True):
    """Fill the empty entries and redo the damaged ones.

    With translate=False the damaged ones are only emptied (= English).
    Returns True when the file changed.
    """
    try:
        with open(po_file, "r", encoding="utf-8") as f:
            entries = _parse_po_entries(f.read())
    except Exception as exc:
        print("ERROR reading {}: {}".format(po_file, exc))
        return False

    overrides = load_overrides(target_lang)
    todo = []
    changed = False
    damaged = 0
    for index, lines in enumerate(entries):
        msgid, _ = _read_po_field(lines, "msgid")
        msgstr, _ = _read_po_field(lines, "msgstr")
        # Headers, plurals and comments stay as they are.
        if not msgid or msgstr is None or _is_plural(lines):
            continue
        # A fuzzy entry is msgmerge's guess from a similar old string (often
        # wrong, and excluded from the .mo). Damaged placeholders crash the
        # plugin. Both are emptied, then translated again.
        is_damaged = bool(msgstr) and not _placeholders_ok(msgid, msgstr)
        if is_damaged or (translate and _is_fuzzy(lines)):
            damaged += is_damaged and not _is_fuzzy(lines)
            entries[index] = _clear_fuzzy(
                _replace_po_field(lines, "msgstr", ""))
            changed = True
        elif msgstr.strip():
            continue
        # Reviewed by hand: apply_overrides() sets it, no request needed.
        if msgid in overrides:
            continue
        known = _glossary(msgid.strip(), target_lang) if translate else None
        if known:
            entries[index] = _replace_po_field(
                entries[index], "msgstr", _same_blanks(msgid, known))
            changed = True
        else:
            todo.append((index, msgid))

    translated_count = 0
    if translate and todo:
        results = translate_many([msgid for _, msgid in todo], target_lang)
        for (index, msgid), translated in zip(todo, results):
            if not translated or translated == msgid.strip():
                continue
            entries[index] = _replace_po_field(
                entries[index], "msgstr", _same_blanks(msgid, translated))
            translated_count += 1
            # Full pair in the log: wrong ones can be corrected in
            # locale/overrides/<lang>.po
            print("  [auto-translated] {!r} -> {!r}".format(
                msgid[:80], translated[:80]))

    if translate or damaged:
        print("  {}: {} new translations, {} damaged removed".format(
            target_lang, translated_count, damaged))
    if changed or translated_count:
        try:
            _write_entries(po_file, entries)
            return True
        except Exception as exc:
            print("ERROR writing {}: {}".format(po_file, exc))
    return False


# ============================================================
# MANUAL OVERRIDES (glossary)
# ============================================================
# locale/overrides/<lang>.po holds translations reviewed by hand. They are
# applied at EVERY run, after msgmerge and machine translation and before
# the .mo files are compiled: an entry listed there always wins, even over
# an existing (wrong) translation. Standard PO syntax, editable with Poedit.

OVERRIDES_DIR = join(LOCALE_DIR, "overrides")


def load_overrides(lang_code):
    path = join(OVERRIDES_DIR, "{}.po".format(lang_code))
    if not exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except Exception as exc:
        print("ERROR reading overrides {}: {}".format(path, exc))
        return {}
    overrides = {}
    for lines in _parse_po_entries(text):
        msgid, _ = _read_po_field(lines, "msgid")
        msgstr, _ = _read_po_field(lines, "msgstr")
        if msgid and msgstr:
            overrides[msgid] = msgstr
    return overrides


def apply_overrides(po_file, lang_code):
    """Force the reviewed translations of locale/overrides/<lang>.po."""
    overrides = load_overrides(lang_code)
    if not overrides or not exists(po_file):
        return 0
    with open(po_file, "r", encoding="utf-8") as f:
        entries = _parse_po_entries(f.read())
    changed = 0
    output = []
    for lines in entries:
        msgid, _ = _read_po_field(lines, "msgid")
        msgstr, _ = _read_po_field(lines, "msgstr")
        new = overrides.get(msgid) if msgid else None
        if new is not None and msgstr is not None:
            if not _placeholders_ok(msgid, new):
                print(
                    "  [override SKIPPED, placeholders differ] {!r}".format(msgid))
            elif new != msgstr or any(
                    line.startswith("#,") and "fuzzy" in line for line in lines):
                lines = _replace_po_field(lines, "msgstr", new)
                # a reviewed translation is never fuzzy
                lines = [
                    ln for ln in lines if not (
                        ln.startswith("#,") and ln.strip() == "#, fuzzy")]
                lines = [
                    ln.replace(
                        ", fuzzy",
                        "") if ln.startswith("#,") else ln for ln in lines]
                changed += 1
        output.append(lines)
    if changed:
        with open(po_file, "w", encoding="utf-8") as f:
            f.write("\n\n".join("\n".join(e) for e in output) + "\n")
    print("  {}: {} overrides applied ({} in glossary)".format(
        lang_code, changed, len(overrides)))
    return changed


def ensure_directory_structure(lang_code):
    lc_messages_dir = join(LOCALE_DIR, lang_code, "LC_MESSAGES")
    try:
        makedirs(lc_messages_dir, exist_ok=True)
        return lc_messages_dir
    except Exception as exc:
        print("ERROR creating directories for {}: {}".format(lang_code, exc))
        return None


# ============================================================
# STRING EXTRACTION
# ============================================================

def clean_strings(strings):
    cleaned = []
    seen = set()
    for value in strings:
        # Keep leading/trailing blanks: gettext looks up the exact string.
        if not value or not value.strip() or value in seen:
            continue
        if value in {
            "{0}",
            "{1}",
            "{2}",
            "{3}",
            "{4}",
            "{5}",
            "{6}",
            "{7}",
            "{8}",
                "{9}"}:
            continue
        if re.match(r"^[0-9\s\W]+$", value):
            continue
        seen.add(value)
        cleaned.append(value)
    return cleaned


def extract_xml_strings():
    xml_file = join(PLUGIN_DIR, "setup.xml")
    if not exists(xml_file):
        print("INFO: setup.xml not found; skipping XML extraction.")
        return []

    strings = []
    try:
        root = ET.parse(xml_file).getroot()
        for attribute in ("text", "description", "title"):
            for elem in root.findall(".//*[@{}]".format(attribute)):
                value = elem.get(attribute) or ""
                if value.strip() and not re.match(
                        r"^#[0-9a-fA-F]{6,8}$", value.strip()):
                    strings.append(value)
    except Exception as exc:
        print("ERROR parsing XML: {}".format(exc))
        return []

    result = clean_strings(strings)
    print("XML: found {} unique strings".format(len(result)))
    return result


def _have(tool):
    """True if a GNU gettext tool is installed (on a receiver it usually is not)."""
    return shutil.which(tool) is not None


def _extract_python_strings_ast(py_files):
    """Pure Python extraction (no xgettext): _("..."), N_("..."), ngettext("...", ...)."""
    strings = []
    for path in sorted(py_files):
        try:
            with open(path, "r", encoding="utf-8") as f:
                tree = ast.parse(f.read(), path)
        except Exception as exc:
            print("ERROR parsing {}: {}".format(path, exc))
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            func = node.func
            name = getattr(func, "id", getattr(func, "attr", ""))
            if name not in ("_", "N_", "ngettext"):
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                strings.append(arg.value)
    result = clean_strings(strings)
    print("Python (built-in extractor): found {} strings".format(len(result)))
    return result


def extract_python_strings():
    py_files = []
    for root_dir, _, files in walk(PLUGIN_DIR):
        # Do not scan generated locale/build/cache directories.
        if any(part in root_dir.replace("\\", "/").split("/")
               for part in (".git", "venv", "__pycache__")):
            continue
        for filename in files:
            if filename.endswith(".py") and not filename.startswith(
                    "test_") and filename != "update_translations.py":
                py_files.append(join(root_dir, filename))

    if not py_files:
        print("No Python files found")
        return []

    if not _have("xgettext"):
        return _extract_python_strings_ast(py_files)

    temp_pot = join(PLUGIN_DIR, "temp_python.pot")
    cmd = [
        "xgettext",
        "--no-wrap",
        "-L",
        "Python",
        "--from-code=UTF-8",
        "-k_",
        "-kN_",
        "-kngettext:1,2",
        "-kpgettext:1c,2",
        "--add-comments=TRANSLATORS:",
        "-d",
        PLUGIN_NAME,
        "-s",
        "-o",
        temp_pot,
    ] + py_files

    try:
        process = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True)
        if process.returncode != 0:
            print("ERROR xgettext: {}".format(process.stderr.strip()))
            return []
        strings = []
        if exists(temp_pot):
            with open(temp_pot, "r", encoding="utf-8") as f:
                entries = _parse_po_entries(f.read())
            for entry in entries:
                msgid, _ = _read_po_field(entry, "msgid")
                if msgid:
                    strings.append(msgid)
            remove(temp_pot)
        result = clean_strings(strings)
        print("Python: found {} strings".format(len(result)))
        return result
    except OSError as exc:
        print("ERROR running xgettext: {}".format(exc))
        return []
    except Exception as exc:
        print("ERROR extracting Python strings: {}".format(exc))
        return []


# ============================================================
# POT FILE GENERATION
# ============================================================

def update_pot_file(xml_strings, py_strings):
    makedirs(LOCALE_DIR, exist_ok=True)
    all_strings = sorted(set(clean_strings(xml_strings + py_strings)))
    print("TOTAL: {} unique strings".format(len(all_strings)))

    # Preserve the existing POT header if present.
    header = ""
    if exists(POT_FILE):
        try:
            with open(POT_FILE, "r", encoding="utf-8") as f:
                old_content = f.read()
            old_entries = _parse_po_entries(old_content)
            if old_entries and any(line.startswith('msgid ""')
                                   for line in old_entries[0]):
                header = "\n".join(old_entries[0])
        except Exception:
            pass

    with open(POT_FILE, "w", encoding="utf-8") as f:
        if header:
            f.write(header + "\n\n")
        else:
            f.write("# {} translations\n".format(PLUGIN_NAME))
            f.write("# Copyright (C) 2025 Lululla Team\n")
            f.write(
                "# This file is distributed under the same license as the package.\n")
            f.write('msgid ""\nmsgstr ""\n')
            f.write('"Project-Id-Version: {}\\n"\n'.format(PLUGIN_NAME))
            f.write('"MIME-Version: 1.0\\n"\n')
            f.write('"Content-Type: text/plain; charset=UTF-8\\n"\n')
            f.write('"Content-Transfer-Encoding: 8bit\\n"\n\n')

        for msgid in all_strings:
            f.write("msgid {}\nmsgstr \"\"\n\n".format(
                json.dumps(msgid, ensure_ascii=False)))

    print("Updated .pot file: {}".format(POT_FILE))
    return len(all_strings)


# ============================================================
# PO VALIDATION / LANGUAGE CONFIGURATION
# ============================================================

DEFAULT_KEEP_LANGS = [
    "en", "it", "fr", "de", "es", "pt", "ru", "zh", "ja", "ar",
    "hi", "bn", "id", "tr", "ko", "vi", "pl", "uk", "fa", "th",
]

_env_langs = environ.get("KEEP_LANGS", "").strip()
if _env_langs:
    STANDARD_LANGUAGES = [lang.strip()
                          for lang in _env_langs.split(",") if lang.strip()]
    print(
        "KEEP_LANGS from environment: {}".format(
            ", ".join(STANDARD_LANGUAGES)))
else:
    STANDARD_LANGUAGES = list(CONFIG.get("languages") or DEFAULT_KEEP_LANGS)
    print("Languages: {}".format(", ".join(STANDARD_LANGUAGES)))


def create_template_po_file(po_file, lang_code):
    try:
        with open(POT_FILE, "r", encoding="utf-8") as f:
            pot_content = f.read()
        entries = _parse_po_entries(pot_content)

        with open(po_file, "w", encoding="utf-8") as f:
            f.write("# {} translations\n".format(PLUGIN_NAME))
            f.write('msgid ""\nmsgstr ""\n')
            f.write('"Project-Id-Version: {}\\n"\n'.format(PLUGIN_NAME))
            f.write('"Language: {}\\n"\n'.format(lang_code))
            f.write('"MIME-Version: 1.0\\n"\n')
            f.write('"Content-Type: text/plain; charset=UTF-8\\n"\n')
            f.write('"Content-Transfer-Encoding: 8bit\\n"\n\n')
            for entry in entries:
                msgid, _ = _read_po_field(entry, "msgid")
                if msgid:
                    f.write(
                        "msgid {}\nmsgstr \"\"\n\n".format(
                            json.dumps(
                                msgid, ensure_ascii=False)))
        return True
    except Exception as exc:
        print("ERROR creating template for {}: {}".format(lang_code, exc))
        return False


def _read_catalog(path):
    """{msgid: msgstr} of a .po/.pot file (singular entries)."""
    out = {}
    with open(path, "r", encoding="utf-8") as f:
        for entry in _parse_po_entries(f.read()):
            msgid, _ = _read_po_field(entry, "msgid")
            msgstr, _ = _read_po_field(entry, "msgstr")
            if msgid is not None and (not msgid or not _is_fuzzy(entry)):
                out[msgid] = msgstr or ""
    return out


def _merge_po_python(po_file, lang_code):
    """Like msgmerge: the .po gets exactly the strings of the .pot, keeping its translations."""
    old = _read_catalog(po_file)
    pot = [k for k in _read_catalog(POT_FILE) if k]
    with open(po_file, "w", encoding="utf-8") as f:
        f.write("# {} translations\n".format(PLUGIN_NAME))
        f.write('msgid ""\nmsgstr ""\n')
        f.write('"Project-Id-Version: {}\\n"\n'.format(PLUGIN_NAME))
        f.write('"Language: {}\\n"\n'.format(lang_code))
        f.write('"MIME-Version: 1.0\\n"\n')
        f.write('"Content-Type: text/plain; charset=UTF-8\\n"\n')
        f.write('"Content-Transfer-Encoding: 8bit\\n"\n\n')
        for msgid in pot:
            f.write("msgid {}\nmsgstr {}\n\n".format(
                json.dumps(msgid, ensure_ascii=False),
                json.dumps(old.get(msgid, ""), ensure_ascii=False)))


def _write_mo_python(po_file, mo_file):
    """Like msgfmt: compiles a .po into a .mo (untranslated strings are left out)."""
    cat = _read_catalog(po_file)
    header = cat.pop("", "") or "Content-Type: text/plain; charset=UTF-8\n"
    items = sorted([(k, v) for k, v in cat.items() if v] + [("", header)])
    ids = b""
    strs = b""
    offsets = []
    for k, v in items:
        kb, vb = k.encode("utf-8"), v.encode("utf-8")
        offsets.append((len(ids), len(kb), len(strs), len(vb)))
        ids += kb + b"\0"
        strs += vb + b"\0"
    n = len(items)
    keystart = 7 * 4 + 16 * n
    valuestart = keystart + len(ids)
    koffsets, voffsets = [], []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    data = struct.pack("Iiiiiii", 0x950412de, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    data += struct.pack("%di" % len(koffsets), *koffsets)
    data += struct.pack("%di" % len(voffsets), *voffsets)
    with open(mo_file, "wb") as f:
        f.write(data + ids + strs)


def _read_text(path):
    """UTF-8 (with or without BOM); old files may still be Windows-1252."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    return _collapse_backslashes(text.replace("\r\n", "\n"))


def _collapse_backslashes(text):
    r"""An old version of this script doubled the backslashes of every "\n" at
    each run: "Description:\n" ended up with millions of them (67 MB files).
    Back to one, the entry matches the code and its translation is saved."""
    if "\\" * 4 not in text:
        return text

    def _single(match):
        run, tail = match.group(1), match.group(2)
        if tail == '"' and match.group(3) is not None:
            return '"'          # closing quote of the line
        if tail:
            return "\\" + tail
        return "\\\\" if len(run) >= 8 else run

    return re.sub(r'(\\{4,})([nt"]?)($)?', _single, text, flags=re.MULTILINE)


def _repair_line(line):
    r"""Backslashes gettext refuses: "\ n" becomes "\n", others are doubled."""
    if '"' not in line or (line.startswith("#") and
                           not line.startswith("#~")):
        return line
    # A quote inside the text without its backslash.
    whole = re.match(r'((?:#~ ?)?(?:msgid |msgstr )?")(.*)("\s*)$', line)
    if whole:
        line = whole.group(1) + re.sub(
            r'(\\.)|"', lambda m: m.group(1) or '\\"',
            whole.group(2)) + whole.group(3)
    line = re.sub(r"(?<!\\)((?:\\\\)*)\\ +n\b", r"\1\\n", line)
    return re.sub(r"\\(.)", lambda m: m.group(0) if m.group(
        1) in 'abfnrtv"\\x01234567' else "\\\\" + m.group(1), line)


def repair_po_file(po_file, lang_code=None):
    """Repair what makes msgmerge and msgfmt refuse the whole file, so that
    the language stays old for ever: encoding and header, duplicated entries,
    a msgid without its first line, wrong backslashes, newlines at the ends."""
    try:
        with open(po_file, "rb") as f:
            original = f.read()
        text = _read_text(po_file)
    except Exception as exc:
        print("ERROR reading {}: {}".format(po_file, exc))
        return False

    entries = []
    obsolete = []
    seen = {}
    header = None
    for entry in _parse_po_entries(
            "\n".join(_repair_line(ln) for ln in text.split("\n"))):
        if any(ln.startswith("#~") for ln in entry):
            # Old strings no longer in the code: never repeated.
            old_id, _ = _read_po_field(
                [ln[2:].lstrip() for ln in entry if ln.startswith("#~")],
                "msgid")
            if old_id is not None:
                obsolete.append((old_id, entry))
            continue
        # Loose comments of an entry that is gone.
        if entries and all(ln.startswith("#") for ln in entry):
            continue
        first = next((i for i, ln in enumerate(entry)
                      if not ln.startswith("#")), None)
        if first is not None and entry[first].startswith('"'):
            entry.insert(first, 'msgid ""')
        msgid, _ = _read_po_field(entry, "msgid")
        msgstr, _ = _read_po_field(entry, "msgstr")
        if msgid is None or _is_plural(entry) or any(
                ln.startswith("msgctxt") for ln in entry):
            entries.append(entry)
            continue
        if msgid in seen:
            kept = seen[msgid]
            if msgstr and not _read_po_field(entries[kept], "msgstr")[0]:
                entries[kept] = entry
            continue
        if msgid and msgstr and msgid.strip():
            fixed = msgstr
            # The same line repeated by old runs.
            parts = [ln for ln in fixed.split("\n") if ln.strip()]
            if len(parts) > 1 and len(set(parts)) == 1 and \
                    "\n" not in msgid.strip():
                fixed = parts[0]
            if msgid.startswith("\n") != fixed.startswith("\n"):
                fixed = ("\n" + fixed) if msgid.startswith(
                    "\n") else fixed.lstrip("\n")
            if msgid.endswith("\n") != fixed.endswith("\n"):
                fixed = (fixed + "\n") if msgid.endswith(
                    "\n") else fixed.rstrip("\n")
            if fixed != msgstr:
                entry = _replace_po_field(entry, "msgstr", fixed)
        seen[msgid] = len(entries)
        if msgid == "":
            header = msgstr or ""
        entries.append(entry)

    if header is None:
        entries.insert(0, ['msgid ""', 'msgstr ""'])
        seen = {"": 0}
        header = ""
    if not re.search(r"charset=utf-?8", header, re.IGNORECASE):
        lines = [ln for ln in header.split("\n") if ln.strip() and not re.match(
            r"(?i)(content-type|content-transfer-encoding|mime-version):", ln)]
        if lang_code and not any(ln.lower().startswith("language:")
                                 for ln in lines):
            lines.append("Language: {}".format(lang_code))
        lines += [
            "MIME-Version: 1.0",
            "Content-Type: text/plain; charset=UTF-8",
            "Content-Transfer-Encoding: 8bit",
        ]
        position = seen[""]
        entry = _replace_po_field(
            entries[position], "msgstr", "\n".join(lines) + "\n")
        entries[position] = [ln for ln in entry if not (
            ln.startswith("#,") and "fuzzy" in ln)]

    known = set(_read_po_field(entry, "msgid")[0] for entry in entries)
    for old_id, entry in obsolete:
        if old_id not in known:
            known.add(old_id)
            entries.append(entry)

    old = _parse_po_entries(original.decode("utf-8", errors="replace"))
    if entries != old:
        _write_entries(po_file, entries)
        print("  repaired: {}".format(po_file[len(PLUGIN_DIR) + 1:]))
        return True
    return False


def _compile_language(lang_code):
    lc_messages_dir = join(LOCALE_DIR, lang_code, "LC_MESSAGES")
    po_file = join(lc_messages_dir, "{}.po".format(PLUGIN_NAME))
    mo_file = join(lc_messages_dir, "{}.mo".format(PLUGIN_NAME))
    if not exists(po_file):
        return
    try:
        if not _have("msgfmt"):
            _write_mo_python(po_file, mo_file)
        else:
            result = subprocess.run(
                ["msgfmt", "--check", "-o", mo_file, po_file],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            if result.returncode != 0:
                print("✗ ERROR compiling {}: {}".format(
                    lang_code, result.stderr.strip()))
                return
        print("✓ Compiled: {}/LC_MESSAGES/{}.mo".format(
            lang_code, PLUGIN_NAME))
    except Exception as exc:
        print("✗ ERROR compiling {}: {}".format(lang_code, exc))


def update_po_files():
    if not exists(POT_FILE):
        print("ERROR: POT file not found")
        return

    existing_languages = []
    if exists(LOCALE_DIR):
        for item in listdir(LOCALE_DIR):
            po_file = join(
                LOCALE_DIR,
                item,
                "LC_MESSAGES",
                "{}.po".format(PLUGIN_NAME))
            if isdir(join(LOCALE_DIR, item)) and exists(po_file):
                existing_languages.append(item)

    all_languages = sorted(
        set(existing_languages).intersection(STANDARD_LANGUAGES))
    all_languages.extend(
        lang for lang in STANDARD_LANGUAGES if lang not in all_languages)
    all_languages = sorted(set(all_languages))

    print(
        "Processing {} languages: {}".format(
            len(all_languages),
            ", ".join(all_languages)))

    repair_po_file(POT_FILE)

    for lang_code in all_languages:
        lc_messages_dir = ensure_directory_structure(lang_code)
        if not lc_messages_dir:
            continue
        po_file = join(lc_messages_dir, "{}.po".format(PLUGIN_NAME))

        if exists(po_file) and not _have("msgmerge"):
            print("Updating: {} (built-in merge)".format(lang_code))
            _merge_po_python(po_file, lang_code)
        elif exists(po_file):
            print("Updating: {}".format(lang_code))
            repair_po_file(po_file, lang_code)
            cmd = [
                "msgmerge",
                "--update",
                "--backup=none",
                "--no-wrap",
                po_file,
                POT_FILE]
            try:
                result = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True)
                if result.returncode != 0:
                    print(
                        "ERROR msgmerge {}: {}".format(
                            lang_code, result.stderr.strip()))
                    continue
                print(" ✓ {} merged".format(lang_code))
            except OSError as exc:
                print(
                    "ERROR running msgmerge for {}: {}".format(
                        lang_code, exc))
                continue
        elif not _have("msginit"):
            print("Creating new: {}".format(lang_code))
            if not create_template_po_file(po_file, lang_code):
                continue
        else:
            print("Creating new: {}".format(lang_code))
            lang_locale = lang_code.replace("_", "-")
            cmd = [
                "msginit",
                "--no-translator",
                "--no-wrap",
                "-i",
                POT_FILE,
                "-o",
                po_file,
                "-l",
                lang_locale]
            try:
                result = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True)
                if result.returncode != 0:
                    print(
                        "msginit failed for {}; creating template".format(lang_code))
                    if not create_template_po_file(po_file, lang_code):
                        continue
            except OSError as exc:
                print("msginit unavailable for {}: {}".format(lang_code, exc))
                if not create_template_po_file(po_file, lang_code):
                    continue

        repair_po_file(po_file, lang_code)
        auto_translate_po_file(po_file, lang_code)
        apply_overrides(po_file, lang_code)

    # The other languages already in the plugin are not translated any more,
    # but they must not crash it: damaged strings removed, overrides applied.
    for lang_code in sorted(set(existing_languages) - set(all_languages)):
        po_file = join(LOCALE_DIR, lang_code, "LC_MESSAGES",
                       "{}.po".format(PLUGIN_NAME))
        changed = repair_po_file(po_file, lang_code)
        if auto_translate_po_file(po_file, lang_code, translate=False):
            changed = True
        if apply_overrides(po_file, lang_code) or changed:
            _compile_language(lang_code)


def compile_mo_files():
    for lang_code in STANDARD_LANGUAGES:
        _compile_language(lang_code)


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 60)
    print("UPDATING TRANSLATIONS: {}".format(PLUGIN_NAME))
    print("=" * 60)

    print("Mode: {}".format(
        "ONLINE (Google)" if ONLINE else "OFFLINE (catalogs only)"))
    print("Folder: {}".format(LOCALE_DIR))

    load_cache_from_disk()

    try:
        xml_strings = extract_xml_strings()
        py_strings = extract_python_strings()

        if not py_strings and not xml_strings:
            print("No strings found. Nothing to update.")
            return

        total = update_pot_file(xml_strings, py_strings)
        if total == 0:
            print("ERROR: no strings available for POT")
            return

        update_po_files()
        compile_mo_files()

    finally:
        save_cache_to_disk()

    print("\n" + "=" * 60)
    print("COMPLETED: {} strings in the catalog".format(
        total if "total" in locals() else 0))
    print("Languages configured: {}".format(len(STANDARD_LANGUAGES)))
    print("Translation cache: {} hits / {} misses".format(_cache_hits, _cache_misses))
    print("=" * 60)


if __name__ == "__main__":
    main()
