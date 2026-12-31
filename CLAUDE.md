# CLAUDE.md

Guidance for AI assistants (Claude Code) working in this repository.

## What this is

Enigma2 set-top-box plugin ("Vavoo Stream Live") that streams live TV
channels from Vavoo/Kool.to. It is **not** a standard installable Python
package — it's a filesystem tree that gets copied verbatim onto an Enigma2
receiver (a Linux-based satellite/IPTV STB running the Enigma2 middleware,
e.g. OpenATV, OpenPLi, Dreambox OS). There is no local dev server or way
to "run" it outside actual Enigma2 hardware/emulation - but `tests/` runs
the real plugin code against a faked Enigma2 (see "Tests" below).

Current version: see `__version__` in
`usr/lib/enigma2/python/Plugins/Extensions/vavoo/__init__.py` (also mirrored
in `CONTROL/control` and `installer.sh`).

License: GPL-2.0-or-later (GNU General Public License v2 or later).

## Repository layout

```
usr/lib/enigma2/python/Plugins/Extensions/vavoo/   # the actual plugin (deployed as-is to the box)
  __init__.py            # constants, paths, PROXY_* URLs, PLUGIN_ROOT, PY2/PY3 flags
  plugin.py              # the entry (Plugins(), main(), autostart) + startVavoo, UpdatePopup,
                          #   MainVavoo, vavoo (channel list), VavooFavourites, VavooSearch
  ui_base.py             # the screens' shared ground: cfg (every setting), keys, skins/themes,
                          #   list rows (m2list/show_list), VavooMenu, NowNextPanel, NOW_PLAYING,
                          #   PreviewWindow, show_keys, the log viewer, ACTIVE, small helpers
  ui_pick.py             # VavooPickScreen, Choose countries, Parental Control, the PIN pad (ask_pin)
  ui_record.py           # memory watch, RECORDINGS, folders / disks, Recordings list + its player
  ui_settings.py         # vavoo_config (Settings), backup / restore, licences, About, open_settings
  ui_guide.py            # VavooGuide (the EPG grid), the reminders service (REMINDERS)
  ui_player.py           # Playstream2, its channel list over the video, sleep timer, info bar
  vavoo_proxy.py         # local HTTP proxy (port 4323): auth/token handling, stream resolution,
                          #   the country guides (/epg), recordings (/file)
                          #   started as an in-process daemon thread (see the proxy-start helpers,
                          #   not a separate subprocess)
  bouquet_manager.py     # builds/exports Enigma2 bouquets (flat + hierarchical) pointing at the proxy
  channel_alias.py       # channel name normalization/aliasing for EPG matching
  vUtils.py              # grab-bag: logging, HTTP helpers, caching, proxy status/health helpers,
                          #   EPG sources (epgshare01 daily, GitHub copy), download/parse/cache,
                          #   channel -> feed-id matching (geil id, alias, cache, curated, names)
  epg_name_utils.py      # channel-name normalization/token-compatibility helpers, shared
                          #   as-is by vUtils.py (on-box) and generate_epg_channel_db.py (off-box) -
                          #   has zero Enigma2 imports so both sides can use the exact same code
  notification_system.py # singleton, thread-safe on-screen notification/toast manager
  vavoo_store.py         # the app's lists and data, no Enigma2 imports: favourites (order,
                          #   folders), hidden countries, parental control (PIN, adult words,
                          #   pause, unlock), backup/restore, initials + colour, search rules,
                          #   a pure-Python PNG writer for the initials tiles / padlock
  vavoo_record.py        # recordings, no Enigma2 imports: Recorder (ffmpeg -c copy -f mpegts
                          #   into a pipe, whole TS packets into a .ts, re-resolve and go on in
                          #   the same file, "seconds -> byte" index), the pause buffer, list /
                          #   delete recordings, the ids vavoo_proxy's /file may serve
  vavoo_rules.py         # 2.00, no Enigma2 imports: a programme's theme (the app's Themes.kt),
                          #   alerts / series turned into timers (Rules.kt's scan)
  vavoo_qr.py            # 2.00: QR codes in plain Python (byte mode, level M, v1-10) -> PNG
  vavoo_web.py           # 2.00, what the proxy serves the phone: favourites from the Android
                          #   app (FavTransfer), the remote in the browser (/remote/<key>)
  web/remote.html        # the remote's page (no libraries; texts via textContent)
  vavoo_theme.py         # the themes (Prism/Halo/Orbit = the Android app's Look/Geo tables):
                          #   builds every screen's skin XML for hd/fhd/wqhd - no Enigma2 imports
  make_theme_assets.py   # dev-time script: draws skin/themes/<theme>/<hd|fhd|wqhd>/*.png
                          #   (pure Python, no Pillow) from vavoo_theme.asset_specs()
  vavoo_stats.py         # anonymous opt-out startup/heartbeat telemetry (no PII)
  Console.py             # generic subprocess-output Screen used for shell commands in the UI
  update_translations.py # dev-time script: extracts strings, updates .po/.pot, compiles .mo
  xml2pot.py             # dev-time helper: pulls translatable strings out of skin XML into .pot
  check_skin_consistency.py # dev-time script: compares widget name= sets across hd/fhd/wqhd skins
  generate_epg_channel_db.py # dev-time script: matches a country's live Vavoo channel list
                          #   against its own epg_<cc>.xml feed (not Rytec) to bootstrap a
                          #   curated channel-name -> EPG-feed-id mapping
  locale/<lang>/LC_MESSAGES/vavoo.{po,mo}  # gettext translations, ~90 languages
  skin/{hd,fhd,wqhd}/*.xml   # per-resolution skin layouts (HD, FullHD, WQHD/4K) = the Classic theme
                            #   (vavoo_pick.xml: Choose countries / Parental; vavoo_pin.xml: PIN pad)
  skin/themes/<theme>/      # theme backgrounds (bg*_hd/fhd.jpg, the app's) + drawn PNGs per resolution
  skin/cowntry/*.png, skin/pics/*.png    # flags, icons
  skin/images*/<choice>.png + <choice>_<W>x<H>.jpg  # Classic's backgrounds (images = HD,
                          #   images_new = Full HD / WQHD; the .jpg from tests/make_backgrounds.py)
  fonts/*.ttf               # cvfont (MavenPro-Medium = Liberation Sans) + the themes' Lexend,
                            #   Manrope, Sora, Oxanium (SIL OFL, licence texts beside them)
  keymap.xml             # the plugin's own keys (VavooPlayerActions, VavooListActions,
                          #   VavooMainActions), loaded by ui_base.py's load_keymap() -
                          #   the same on every image
  plugin.png             # plugin icon shown in Enigma2 menu

CONTROL/                 # Debian/ipkg package control files (control, postinst, postrm, preinst)
enigma2-plugin-extensions-vavoo.bb   # Yocto/OpenEmbedded bitbake recipe (alternate packaging path)
installer.sh              # curl|bash-style installer: detects OS/Python version, installs deps, deploys plugin, restarts box
update_all_plugins.py     # repo-root dev script: finds every plugin's locale dir and runs its update_translations.py
.github/workflows/         # CI (see below)
tests/                     # the tests: Enigma2 faked, the real plugin code run (see "Tests")
                          #   (+ headless_proxy.py: the proxy without a box, for the EPG DB workflow;
                          #   probe_sites.py: what each Vavoo / Geil site answers, probe_sites.yml)
screen/                    # README screenshots: <theme>_<screen>.jpg = the Full HD skins drawn
                          #   with sample data (README links them as /screen/..., so the plugin
                          #   folder's identical readme.md works too); screen1-9 = old (1.61);
                          #   <theme>_settings.jpg comes from tests/draw_settings.py;
                          #   remote_phone.jpg = the remote's page in Prism, Halo and Orbit
                          #   (Chromium at a phone's size, a fake box with sample data)
```

There is exactly one plugin in this repo (`vavoo`); `update_all_plugins.py`
is written generically (as if for a multi-plugin monorepo) but currently
only ever discovers this one.

## Architecture

**Plugin process (`plugin.py` + `ui_*.py`)** — runs inside Enigma2's own
Python interpreter. The `Screen` subclasses (Enigma2's UI framework, similar
in spirit to a single-activity mobile app) live in layers, each importing
only the ones below it: `ui_base` → `ui_pick` → `ui_record` →
`ui_settings` → `ui_guide` → `ui_player` → `plugin`. plugin.py has the
main menu (`MainVavoo`), channel/category browsing (`vavoo`),
`VavooFavourites`, search (`VavooSearch`), startup (`startVavoo`) and
`Plugins(**kwargs)`, the Enigma2 entry point returning `PluginDescriptor`s
for the menu, plugin-menu, and autostart hooks (Enigma2 loads
`Plugins.Extensions.vavoo.plugin`, so that stays its name). Rules:
- A module never imports a higher one at its top (Python 2 fails on
  an import cycle there): the upward calls import inside the
  function (`vavoo_config` → `VavooFavourites` / `check_configuring` /
  `offer_update`, `play_reminder` → `main`). A new upward need does the
  same.
- Imports are relative and explicit (`from .ui_base import (...)`, no
  `*`); each module has the credit header, its own `print =
  make_print("PLUGIN")` and the notification fallbacks it uses.
- Names rebound with `global` at run time (`_session`, `first`,
  `_update_check_*`, `auto_start_timer`...) live in plugin.py, which no
  module imports from at its top: a `from x import NAME` copy would
  keep the old value. Shared state elsewhere is an object changed in
  place (`cfg`, `ACTIVE`, `NOW_PLAYING`, `RECORDINGS`, `REMINDERS`,
  caches).
- Side effects at import run once, in their module: the config
  declarations, `load_keymap()`, the data migrations
  (`_move_data_out_of_plugin_folder()` in ui_base,
  `_move_parental_out_of_settings()` in ui_pick),
  `vavoo_record.set_logger(print)`.

**Themes (`vavoo_theme.py`)** — the plugin follows the companion Android
app (`pQu4k3r/vavoo_android`): its `Look` (colours, radii, fonts per
theme) and `Geo` (widget positions, in this plugin's own FHD skin
coordinates) tables are carried over and every screen's skin is built
from them for the box's resolution. Rules:
- Classic (`cfg.theme == "classic"`) is never built: builders return
  None and the screen loads its XML file as always. `ui_base.py`'s
  `load_screen_skin(kind, classic_file, ...)` returns `(text, themed)`;
  `build_theme_skin()` is all or nothing (if the list skin cannot be
  built, or a referenced picture / theme font is missing, no screen
  uses the theme) and caches per settings.
- Skins are built for `THEME_WIDTH` (2560 / 1920 / 1280, the Classic
  tiers), and a picture's declared size must equal the PNG's: sizes
  come from `asset_pixel_size()`, which `make_theme_assets.py` draws
  to. Change a size or colour in the tables → re-run
  `make_theme_assets.py` and commit the PNGs. Selection bars are exactly
  one listbox row high; a list's row height is its height shared by
  whole rows (`list_metrics()`), and `m2list` / `show_list()` use the
  same metrics (icons scaled with `ePicLoad` once each, `scaled_icon()`:
  `_icon_cache`, the least recently used out at `_ICON_CACHE_MAX`;
  Classic's logos too).
- Colours in the tables are Android `#AARRGGBB` (AA = opacity);
  `e2_color()` converts to Enigma2's inverted transparency.
- A theme skin names only widgets its screen creates: the list skin
  adds `key_menu` / `key_info` (every list screen calls
  `add_key_hint_labels()`); the time labels of Now/Next are 1 px there.
- Keys follow the app in every theme: main menu Exit / Favourites /
  Search all / Reload List; channel list Back / Add-Remove Fav / Search
  / Full Screen; Favourites Back / Remove Fav / Move (Done) / Folder; MENU opens `open_action_menu()` (`VavooMenu` in a
  theme, `ChoiceBox` in Classic) holding Settings and the Enigma2 tools
  (bouquets, EPG import, cache fix, token, log, about).
- Screens with no Classic file of their own get a built Classic-coloured
  skin instead of None: `player_list_classic()` (the player's channel
  list). The player bar (`player_bar`) is themes-only: Classic keeps
  `skinName = 'MoviePlayer'` and the top overlays, and only creates the
  bar's widgets (`PLAYER_BAR_LABELS` + logo / info_box /
  progress_track / progress) when the theme skin is used.
- Main-list counts come from `vavoo_proxy.proxy.country_counts()`
  (in-process, from `cat()`'s background thread; grouped like
  `/channels`, computed once per catalog), its countries from the
  instance's `countries_list` (what `/countries` answers), and a
  country's channels (`vavoo.cat()`, thread "vv-channels") from its
  `channel_rows()` - over HTTP (`channels_over_http()`, 1.94's
  `/channels` request) only when that raises, logged with its
  traceback (`trace_error()`, never only `debug()`: 1.95 hid the
  Python 2 error that opened no country); `MainVavoo.cat()` asks
  `/countries` the same way; an instance not `initialized`
  is asked again. `cat()` notes the catalog's
  `catalog_version`; `MainVavoo._follow_catalog()` (from the 10 s
  monitor) runs `cat()` again when a new catalog came in behind the
  saved one (highlight kept). "Reload List" =
  `restart_proxy_in_background(fresh=True)` (waits for a new catalog
  from the network, see "Saved catalog" below).
- The status line is `proxy_status_text(get_proxy_status(), total)`
  (plugin.py), read in-process: "✓ Geil OK · 9818 ch", "Loading
  channels..." while it starts (booting, or listening without a
  catalog), else what is wrong. The 60 s watchdog checks the port (the
  real proof the server answers) and never restarts a proxy that is
  only booting.
- Settings (`vavoo_config`) are the app's: every row, by section, a
  title row over each (`_section()`: "—— GENERAL", the element
  `cfg.section`, a `ConfigSection` - one fixed value), in the app's
  order: General, Channel lists, Player, Parental control &
  recordings, Connection, then the plugin's own Bouquets & EPG, and
  Backup & help; the actions sit with their settings (Choose
  countries in Channel lists, Reload List in Connection, Check for
  update in Backup & help). UP / DOWN step over the titles round the
  end (`_step()`), CH+ / CH- (`info_page_keys`) go to the next /
  previous section's first row, OK on a title does nothing, and the
  screen never rests on one (`createSetup()` moves off it). Reload
  List = `restart_proxy_in_background(fresh=True)` (MainVavoo fills its
  list again when the settings close); Check for update runs
  `check_remote_installer_version()` in thread "vv-update" and offers a
  newer one through plugin.py's `offer_update()` (UpdatePopup, the
  installer in a Console - shared with the start's check; both popups
  through `open_dialog()`, the start's timer `_check_update_popup_tick()`
  never raises), else says this is the latest. The popup's text is
  installer.sh's `notes="..."` (`check_remote_installer_version()`,
  `changelog=` of an older installer still read): never a line with
  `changelog` and `=` in installer.sh again - 1.95 / 1.96 read that,
  and on DreamOS their popup took Enigma2 down with any text (unicode);
  with nothing found they show "No changelog provided." and update.
  installer.sh stays ASCII (they write it with Python 2's ASCII codec;
  `tests/test_update_popup.py` checks both). Enigma2 only saves / cancels the rows in its
  list, so `createSetup()` remembers every row it built (`_rows_seen`)
  and save / extnok / the GREEN caption use `_all_entries()` /
  `_settings_changed()` - never `self["config"].list` / `.isChanged()`
  (a change in a row that goes away again - Classic's Background, a
  schedule's - would be lost).
- The splash (`startVavoo`) closes `HOLD_MS` (250 ms) after the proxy
  is ready (`_ready_now()`: polled every `POLL_MS` 400 ms, and once as
  its layout is done - opened again with the proxy serving, that is
  all it waits). `add_skin_font()` registers the fonts once per
  Enigma2 (`_fonts_added`); `_start_update_check()` reuses an answer
  under `UPDATE_CHECK_REUSE` (6 h) old (`_update_check_at`), the popup
  still at each opening while a newer version is out.
- A new install's welcome (`ui_pick.run_welcome()`, from
  `startVavoo.clsgo()` when `welcome_needed()`, then `_open_main()`):
  the look (applied at once - MainVavoo is not open yet and
  `build_theme_skin()` caches per theme), Choose countries, a PIN for
  adult channels. `cfg.welcome_done`; `existing_install()` (countries
  asked, favourites, recents, hidden countries, a PIN) marks an install
  in use as welcomed without it. `open_action_menu()` and
  `ask_new_pin()` take `on_cancel` so a flow can go on after EXIT.

**Preview window and player (`ui_base.py`'s `NOW_PLAYING`, `ui_player.py`)** — as in the app, OK on a
channel plays it in the list's preview window and OK again (or BLUE)
opens `Playstream2` full screen on the same stream. One stream at a
time, owned by `NOW_PLAYING` (`_NowPlaying`): `preview_play()` /
`player_take()` (the player carries on without restarting) /
`player_give_back()` (on close with `hand_back`, it keeps playing in
the window) / `preview_stop()` (`MainVavoo.closex()`: stop and put back
the service that played before the plugin opened). The proxy's
`stream_started()` / `stream_ended()` count travels with the stream -
never call them twice for one stream. Both play the address from
`build_stream_sref()` (the plain `/vavoo?channel=` rule below).
`PreviewWindow` retries a preview stream that ends (3 times a minute,
`report_stream_failure()` each time). Every fresh play goes to
"Recently watched" (`remember_recent()` → `vUtils.add_recent()`,
background thread, `/etc/enigma2/vavoo_recent.json`, 20 max). The
player's mini guide uses `vUtils.lookup_schedule()` /
`peek_schedule()` (same rules as `lookup_now_next()`). The player's
keys are the same in every theme and in Classic, one key per function
(no walking a bar with the arrows - that was the app's touch UI): OK
shows / hides the bar, UP/DOWN and CH± zap, GREEN favourite, YELLOW
`chooseStreamSource()`, BLUE `list_key()` (the channel list over the
video), EPG / INFO `open_guide()`, MENU the options via
`open_action_menu(..., layout="player_menu")` (`mainMenu()` and
OpenATV 7's `showMainMenu()` are overridden so MENU never opens
Enigma2's own menu), AUDIO / SUBTITLE Enigma2's own, digits,
0/RECALL, PAUSE / PLAY / PLAY-PAUSE `playpauseService()`, << >>
`seekFwd()` / `seekBack()`; LEFT / RIGHT (`key_left()` /
`key_right()`) only move behind live. The themes' bar buttons are
captions of those keys, one row: the colour keys plus "EPG Guide" and
"MENU Options" (`PLAYER_SMALL_KEYS`; AUDIO / 0 recall are not shown -
the bar looks like a receiver's - but work and are in HELP), never
selected, and the date sits under the clock; Classic's top line is `classic_help_line()` (the keys, plus
`classic_proxy_problem()` only when the proxy is not right). Change a
key → change `keymap.xml` / the screen's `player_keys()` map, the
fallback ActionMap, `_fill_bar()`'s captions and `classic_help_line()`
together. RED / EXIT / BACK go through `back()`: behind live (Pause
Live TV, below) they return to live first, else `cancel()` closes.

**Keys on every image** — images name the same key differently in
their keymap.xml (OpenATV 7: MENU = `showMenu` in `InfoBarMenuActions`,
which opened Enigma2's main menu in the player; OpenPLi: PLAY =
`unPauseService`; OpenViX: no CH± where lists look), and Enigma2 turns
`InfoBarSeek`'s pause / seek keys off for a stream it cannot seek (live:
PAUSE did nothing). So:
- The players (`Playstream2`, `VavooRecordingPlayer`) use the plugin's
  own `keymap.xml` (context `PLAYER_KEYS`, loaded once at import by
  `load_keymap()` via `keymapparser.readKeymap`, "Own keys loaded" in
  vavoo.log), mapped with `player_keys()` at `PLAYER_KEYS_PRIO` (-3),
  above Enigma2's own handlers (seek / arrow seek -1, menu and audio
  0, show/hide 0-1). Every key there takes all its events: the action
  on the press, "ignore" on release / repeat / hold - so nothing below
  ever acts on the rest of a press. Only flags m b r l (older images'
  parsers know no others). A key the screen does not want maps to a
  no-op rather than falling through to Enigma2's.
- The image-context ActionMaps stay as the fallback (one step lower,
  still above Enigma2's), with every image's names for MENU / pause.
- The list screens take the remote's direct keys the same way:
  `keymap.xml`'s `VavooListActions` (`LIST_KEYS`, `list_keys(actions)`
  at `LIST_KEYS_PRIO` -2, above their own maps and Enigma2's listbox):
  FAV `favourites`, PVR / FILE / VIDEO / LIST `recordings`, TEXT
  `search`, HELP `help`, PLAY `play`, STOP `stop` (`stop_preview()` →
  `NOW_PLAYING.preview_halt()`, which keeps the service to put back),
  REC `record` (`record_channel()`, shared with the player's REC), BACK
  `back`; the main list's EPG is `VavooMainActions` (the favourites'
  guide, `open_favourites_guide()`; OpenPLi calls EPG "info" there).
  0 as the first digit is `play_last_watched()`. Only keys whose
  release no image uses for something a list needs go in there (its
  "ignore" takes the release) - EPG does not, in the shared context.
- HELP: every screen has `show_help()` → `show_keys(session,
  help_rows())`; `help_rows()` lists each key the screen takes (dynamic:
  Favourites while moving). Change a key → `keymap.xml`, the screen's
  maps, its `help_rows()`, README's table and the captions together.
- Never put `EPGSelectActions` in one ActionMap with `ColorActions`:
  OpenATV / OpenViX have RED / YELLOW / BLUE there on the press and
  ColorActions on the release, so a colour key ran twice (the guide's
  YELLOW moved 2 h, Move in Favourites went on and off). List screens
  take INFO / EPG / CH± from `info_page_keys(actions)` (EPGSelectActions
  + ChannelSelectBaseActions, which has CH± as nextBouquet /
  prevBouquet on every image), holding only those names. Same for the
  seek contexts in the players' fallback (their LEFT / RIGHT on the
  release moved a second time).
- Enigma2 dispatches a key to the key lists by priority and stops at
  the first whose action returns non-zero (`eActionMap::keyPressed`);
  a dialog opened on the press gets the release, but ignores it (it
  never saw the press).

**Local proxy (`vavoo_proxy.py`)** — a long-running background HTTP server
started as an in-process daemon thread (`threading.Thread(target=
start_proxy)`, spawned from `run_proxy_in_background()`), monitored/restarted
by `plugin.py` (`MainVavoo`'s watchdog: a port check every 60 s), listening
on `127.0.0.1:4323`. It:
- Obtains/renews the Vavoo auth signature/token (`TOKEN_ADDON_SIG`, renewed
  every ~8-9 min) so bouquets never hit Vavoo's 10-minute anonymous block.
- Resolves `/vavoo?channel=<id>` to a real stream URL via 302 redirect.
  **Enigma2's players re-request this URL on every HLS playlist refresh
  (~every 10 s while a channel is watched)**, because the redirect is
  temporary - so the answer must stay the same address for the whole
  viewing. The resolve cache is therefore an *idle* timeout
  (`RESOLVE_IDLE_TTL`, refreshed on every hit), not an age, and
  `/vavoo` takes no parameters besides `channel`: anything put in that
  URL would be re-applied every refresh. One-off events go through
  in-process calls on `vavoo_proxy.proxy` instead -
  `report_stream_failure(channel_id)` (the player's EOF handler),
  `set_group_source()` / `get_group_sources()` (the player's source
  menu, MENU → Source; the pick is persisted in
  `/etc/enigma2/vavoo_source_prefs.json`).
- Channels with several sources are grouped into one row
  (`grp:<country>:<key>` ids); the proxy stays on one source per group
  and only moves on after repeated failure reports.
- `/channels` is `VavooProxy.channel_rows(country, grouped)` (also
  called in-process: Search all, sub-categories); `&grouped=0` is
  Group Sources off, and what every export asks for (bouquets,
  .m3u files - below). `country_counts(grouped)` follows it.
- Serves `/channels`, `/catalog`, `/countries`, `/status`, `/health`,
  `/refresh_token`, `/group_sources`, `/epg/<country>.xml` (the
  country's guide: `_serve_epg()`, see "EPG sources" below), `/file`,
  and `/shutdown`; before its 404 (GET, and `do_POST`, which serves
  nothing else) it asks `vavoo_web.handle()` - "The phone" below.
- Recordings get a token of their own (`own_signature(slot)`, one slot
  per recording, renewed at `TOKEN_REFRESH_AGE` by the recorder's
  keep-alive; `drop_own_signature()` at its end): Vavoo plays one
  stream per token. `resolve_own(channel_id, slot, force)` never
  touches the shared resolve cache or the group state (the player
  keeps its address); geil needs no token. The ping itself is
  `_request_addon_sig()`, shared with `refresh_addon_sig_if_needed()`.
- A token only where it is needed: `token_required` (set by
  `_install_catalog()`: a Vavoo list with an address that is not one of
  vavoo.to's channel index; an empty Vavoo list counts), read through
  `needs_token()` (never on Geil), is what `/status` / `/health` say
  and what the token monitor
  (`_token_monitor_tick()`) renews for - not on Geil's list nor the
  index, where it was pinged every few minutes for nothing. A
  recording's keep-alive asks `channel_needs_token(channel_id)` (its
  sources, `_channel_candidates()`) before `own_signature()`. The
  status line names the source by `catalog_source`
  (`SOURCE_NAMES`), never by `token_required`.
- `/file?id=&offset=[&follow=1]` serves only ids registered with
  `vavoo_record.register_file()` - never a path (the proxy answers the
  LAN for bouquets). `offset` is rounded down to a 188-byte packet, a
  `Range` counts from it; `follow=1` streams a file still being
  recorded until its `Recorder` ends.
- There is no "proxy disabled" mode: every channel list and stream goes
  through it. `run_proxy_in_background()` never blocks (callers poll
  `is_proxy_ready()`); `restart_proxy_in_background()` is the only
  correct way to restart it, and a stopped `VavooProxy` instance is
  never reused (`start_proxy()` creates a fresh one).
- The plugin reads the proxy's state in-process, never over HTTP:
  `vavoo_proxy.proxy_state()` = `status_of(p)` (what `/status`
  answers) + `booting` / `listening` (server set, not stopped) / `ready`
  / `catalog_version` / `refreshing`, always through the module's
  `proxy` (a restart replaces it). `vUtils.get_proxy_status()` /
  `is_proxy_ready()` wrap it (import inside the function: vavoo_proxy
  imports vUtils). `is_proxy_running()` (a port probe) is only for the
  watchdog.
- One owner of the port: the port answering is not this copy's proxy
  serving. A box loaded the plugin's modules twice in one Enigma2 (the
  same files under a second module name, from outside the plugin - its
  own imports are all relative): the second copy's proxy held 4323 and
  the screens, reading the first copy's `proxy`, waited for ever.
  `INSTANCE_ID` (pid + random) is in `/status` (`instance`, `pid`,
  `module`, `version`); `serving_here()` = this copy's server up, not
  stopped. `run_proxy_in_background()` skips the start only when
  `serving_here()`; with the port held by another copy it starts the
  thread anyway and `start_proxy()` (`port_holder()`, then
  `free_port_from_other_copy()`: `/shutdown`, the port free within
  5 s) takes it over - never an HTTP request on the GUI thread. A port
  held by something that is not a proxy: "taken by another program",
  the booting marker removed, no 3 bind attempts. `delayed_boot_tasks()`,
  the watchdog, `start_vavoo_proxy()` and `cat()` (its wait logged once
  and every 30 s, `run_proxy_in_background()` every 15 s) decide with
  `serving_here()`. vUtils marks each copy (`VAVOO_COPY`) and at import
  logs "Second copy of the plugin: ..." with the import's stack
  (`tests/test_two_copies.py` loads the package twice).
- Saved catalog: every catalog that loads is kept in `CATALOG_FILE`
  (`/etc/enigma2/vavoo_catalog.json.gz`, `save_catalog()`, atomic,
  not written when its hash is the same - the flash).
  `initialize_proxy(use_saved=True)` starts with it
  (`load_saved_catalog(setting)`: format / version / the same
  `catalog_source` setting, or the list of the source the setting is
  pinned to / under `CATALOG_MAX_AGE` 3 days - a box whose clock is not
  set yet takes it - / entries cleaned, at least 100)
  so the port opens at once, and `start_proxy()` then calls
  `start_catalog_refresh()` (thread "vv-catalog": `_download_catalog()`
  - which never touches the catalog in use - then `_install_catalog()`;
  a list whose `catalog_body()` md5 is the one in use
  (`catalog_hash`, the saved file's `hash` at a saved start), of the
  same source and not lent, is not put in use again - "[Catalog]
  Unchanged", no `catalog_version` bump, no list filled again -
  else again while the instance lives: `catalog_retry_wait()`, 1 / 2 /
  5 min (`CATALOG_RETRY_SOON`) while there is no list of the source in
  use, then every `CATALOG_RETRY` 15 min). A source that gives nothing
  with nothing in use (a box: "Vavoo/Kool only", vavoo.to HTTP 500 for
  an hour, 0 countries) does not leave the list empty: `_lend_catalog()`
  puts the saved list (`load_saved_catalog(..., any_setting=True)`) or
  the other source's from the network in use, never saved, with
  `catalog_fallback` = the source waited for; its own list replaces it
  when it answers. Why a source gave nothing is `catalog_errors`
  (`{source: "site words, ..."}`, replaced whole) -
  `catalog_error_text()` "Vavoo: HTTP 500" in `/status`
  (`catalog_error`), on the status line (`proxy_status_text()`: never
  "OK" with 0 channels; a lent list "Geil (Vavoo not answering) ·
  n ch") and on the main list's `NO_CHANNELS_ROW` (`no_channels_text()`;
  OK: the settings when pinned, else Reload List).
  `tests/test_catalog_source.py` has fake sites. `_install_catalog()` builds every index
  aside and then assigns them (a dict in use is never changed; readers
  in other threads see whole dicts) and bumps `catalog_version`.
  `restart_proxy_in_background(fresh=True)` sets `_fresh_start`, read
  once by the next `start_proxy()`: the network only.
- `prefetch(channel_id)`: the player (`Playstream2._schedule_prefetch()`,
  3 s after `zap_to()`, the next channel in the zap's direction - CH+
  +1, CH- -1, the rest +1) has the address resolved ahead, into the
  resolve cache. Geil and vavoo.to's channel index only (Vavoo's API
  plays one stream per token: no resolve on the shared one); a group's
  first source by
  `_ordered_group_members()` (read-only: no `_group_state`); no stream
  count; one at a time (`_prefetch_lock`).
- Vavoo's sites (`__init__.py`, as `tests/probe_sites.py` found them on
  2026-12-14 - run `probe_sites.yml` again before changing them):
  `BASE_SITES` = vavoo.to, kool.to, vavoo.net (the catalog API; vavoo.net
  is another server), `VAVOO_INDEX_SITES` = vavoo.to, vavoo.net,
  voltop.net (the channel index and its play addresses, three servers).
  Left out: kool.ws (kool.to's address), huhu.to and oha.to (HTTP 404:
  not Vavoo's any more). It goes to the next of `BASE_SITES`
  (`_switch_to_next_base()`) on HTTP 451, a resolve on a 5xx
  (`RESOLVE_NEXT_SITE`) or a lost connection (another 4xx is the
  request's: no switch), and (`load_catalog()` over
  `_load_catalog_site()`) the catalog on any first-page failure: an
  HTTP 5xx (asked once more first), no connection, a broken answer.
- When no site gives Vavoo's catalog API (`/mediahubmx-catalog.json`
  answered HTTP 500 "Internal error" on both, to every token and
  request, 2026-11), `load_catalog()` takes vavoo.to's channel index
  (`load_vavoo_index()`: `VAVOO_INDEX_PATH` `/live2/index?...&output=
  json` on `index_site`, else the other `index_sites` in order - the
  one that gave it is `index_site` from then on; user-agent
  `VAVOO/2.6`, no token; kool.to has none). Its entries become catalog
  channels: the id from the play
  address, `fix_geil_name()` on the name ("(1)/(6)/(7)" -> ".b/.c/.s",
  so sources group as Geil's), `tvg_id` as `epg_id`, at least 100. Its
  failure is only logged (`_index_error`): the status line keeps the
  API's error. Its play addresses (`_is_vavoo_index_url()`,
  `/live2/play3/<n>.m3u8`) answer a 302 to a stream server, a new
  address each time: `_resolve_vavoo_index()` asks once (no redirect
  followed) and caches the `Location` like any resolve - no token for
  the player, a recording (`resolve_own()`) or `prefetch()`
  (`tests/test_vavoo_index.py`). The index gives every play address
  on vavoo.to, whichever site listed it; one that fails there is asked
  on the same path of the next index site (`_index_play_candidates()`:
  one try each, "[Vavoo] Index play via ..."), the address as the
  index gave it staying the cache key and what the catalog keeps; the
  site that played then goes first (`_index_play_site`) until the
  address's own plays again.
- It listens on every address (bouquets and `/playlist.m3u` serve other
  devices), but its controls (`LOCAL_ONLY_PATHS`: `/shutdown`,
  `/refresh_token`) answer only the box itself (`is_loopback()`, 403
  otherwise): anything on the network, even a web page with an
  `<img src>`, could stop every channel. A new control goes there.
- Bouquets and M3U exports embed proxy URLs
  (`http://127.0.0.1:4323/vavoo?channel=...`), not raw Vavoo URLs — this is
  the core trick that makes streams stable.

**Bouquets (`bouquet_manager.py`)** — writes Enigma2 bouquet files (flat or
per-category/hierarchical) that reference the proxy, matches each
channel to its country's EPG feed (`find_match()`, below) for the
EPGImport channels file, and can reorganize bouquet position
(top/bottom of channel list). The match result's `feed_id` key is the
channel's id in the country's EPG feed. Every source of a channel is
its own entry, under its catalog name ("SIC .b", "SIC .c", "SIC .d"):
`get_channels_from_proxy()` (both exports, manual and scheduled) and
the settings' M3U `get_channels_for_country()` ask `/channels` with
`&grouped=0`, whatever `cfg.group_sources` says (a bouquet has no
source menu); old bouquets' `grp:` entries still resolve.
`channel_alias.normalize_channel_name()` strips any source tag (the
proxy's `_GROUP_SUFFIX_RE` rule, plus `.c`/`.s`/`.b` with no space) so
each source finds the alias (`tests/test_export_sources.py`).
Their `#NAME` is `bouquet_title(name)` = `BOUQUET_TITLE_PREFIX`
"Vavoo ★ " + the country / category (as the favourites', "Vavoo ★
Favourites"), written as text; the file names stay from `name`.
`retitle_vavoo_bouquets()` (plugin.py's `retitle_bouquets_in_background()`
from `main()`, thread "vv-retitle", under `export_lock` when free) gives
the bouquets exported before their prefix - only the `#NAME` line.
- A country's export (`export_bouquet_async()`, thread) has two steps:
  the bouquet (seconds; "Bouquet ready" only while that country's
  screen is open) and the guide's matching
  (`process_epg_matching_background()`, minutes on a slow box, more
  while a channel plays). Its messages after that go to
  `vavoo._on_export_complete()`, which only logs them once the plugin
  was left (`ACTIVE["main"]` is None) - a DM920 showed "EPG processing
  completed" over the TV well after the exit.
- Enigma2 reads the bouquets again only through `vUtils.ReloadBouquets(
  delay)`, which every write of a bouquet (or of bouquets.tv) calls:
  one reload waits at a time (`_reload_state`; a call while one waits
  moves it to the later of the two times, on the GUI thread), so an
  export's bouquet, bouquets.tv and guide cost one reload (seconds on
  a DM920). `MainVavoo.closex()` reloads nothing (it did at every exit,
  for nothing); a new writer calls `ReloadBouquets()`
  (`tests/test_reload.py`).
- The favourites bouquet (`FAVOURITES_BOUQUET` =
  `userbouquet.vavoo_favourites.tv`, "Vavoo ★ Favourites"):
  `favourites_bouquet_lines()` - a marker (`#SERVICE
  1:64:<n>:0:0:0:0:0:0:0::<country>`) per country of
  `vavoo_store.favourites_by_country()`, its channels as a country
  bouquet writes them (`unique_fallback_sref()` of the id + the proxy
  address: the bouquet needs no matching), the channels that ask for
  the PIN (`is_channel_locked()`) left out. `export_favourites_sync()`
  (under `export_lock`) writes it, registers it, puts
  `Favourites||favourites|time` in the bouquet list (the scheduled
  update's `FAVOURITES_EXPORT` branch) and matches its guide per
  country; `remove_favourites_bouquet()`. plugin.py's
  `export_favourites_bouquet()` (thread "vv-favbouquet", Favourites →
  MENU) and the follow: `vavoo_store.on_favourites_changed()` →
  `_favourites_changed()` → written again `FAVOURITES_FOLLOW_DELAY`
  10 s after the last change, when exported.
- A country's EPG channels file (`vavoo_<cc>.channels.xml` under
  `vUtils.EPGIMPORT_DIR`, never a literal path) is shared by every
  bouquet that plays its channels: `write_epg_mapping_file(...,
  bouquet_dir)` keeps the entries already there that a Vavoo bouquet
  on disk still holds (`_bouquet_service_refs()`; the bouquet is
  written before its mapping), `remove_bouquets_by_name(name)` calls
  `prune_epg_mapping_file(cc)` (only the entries no bouquet holds go;
  the file goes when empty) - exporting the favourites never takes a
  country bouquet's guide, nor the other way round
  (`tests/test_fav_countries.py`).

**EPG sources (`vUtils.py`, `vavoo_proxy.py`'s `_serve_epg()`)** — as
the Android app (`Epg.kt`): a country's programmes come from its daily
files at epgshare01.online (`__init__.py`'s `EPG_DAILY_URL` /
`EPG_DAILY_SOURCES`, the app's table; the Balkans = BA1 + HR1 + RS1)
first, the GitHub copy (`EPG_COPY_URL`, Belfagor2005/vavoo-player) when
they fail or are out of date. The proxy's `/epg/<cc>.xml` is the one
place that chooses, so the plugin's guide, `_get_epg_feed_index()` and
EPGImport (`update_epg_sources()`) all read the same address:
- `epg_daily_urls(cc)` gives the files, or [] (no daily files, or
  `mark_epg_daily_unusable()`: a failure 5 min, out of date 6 h);
  `country_epg_chunks(cc, urls)` yields plain XMLTV bytes - one file
  as it is, several as one guide (each channel from the first file
  that has it, with that file's programmes). The proxy answers 200 +
  `X-Vavoo-EPG: daily`, or 302 to the copy when the first `next()`
  raises (`EpgFeedStale` = out of date). Never a .gz to EPGImport.
- Several files go in two passes: all channels first (each file read
  up to its first programme), then the programmes (files opened
  again) - `_read_epg_feed_channels()` stops at the first
  `<programme>`. `_XmltvPieces` cuts the bytes into elements by
  regex, no XML tree.
- `open_url_stream()` unpacks gzip by Content-Encoding or by the first
  bytes (1f 8b: a .gz file) and exposes `headers`. A daily file with a
  `Last-Modified` over 3 days old is out of date, and so is a daily
  guide `_download_epg_guide()` finds with no programme still to end
  (`_guide_is_current()`): marked, and fetched again (the copy).

**EPG matching (`vUtils.py`'s `VavooEPGMatcher` + `channel_alias.py`)** —
finds a channel's id in its country's feed, caches matched/unmatched
channels to `/etc/enigma2/vavoo_epg_cache.json` and
`..._unmatched_cache.json`. `find_match()`'s chain (as the app): the
source catalog's own guide id (`epg_guide_id`, geil.to's "tvg") →
country-gated `channel_alias.ALIAS_MAP` → local per-box cache →
**curated channel database** (below) → the feed's own display names
(`_match_feed_name()`) → unmatched. Every id from the first three must
be one the feed has: `_feed_spelling(id, feed_ids)` gives the feed's
own spelling (exact, else upper/lower case, else the dots) or None;
with no feed index (the fetch failed) an alias / cache id counts as
it is. There is no Rytec matching and no satellite priority any more
(its srefs were thrown away for `unique_fallback_sref()`, its ids are
mostly not the feeds', and it was the heaviest part); don't bring them
back. `_resolve_guide_channel()` takes the guide id straight from the
loaded guide first (no matcher). `VavooEPGMatcher` is a per-process singleton
(`get_epg_matcher()`) called concurrently from real usage (a bouquet
export's background thread vs. a per-channel EPG-overlay daemon thread
spawned by watching TV) — its `cache`/`normalized_index`/`new_matches`
mutations are guarded by `self._cache_lock` (an `RLock`), taken by
`find_match()` and by every external mutator
(`update_complete_cache()`, `clean_cache_and_unmatched()`).
`CACHE_FILE`'s read-modify-write has its own `_cache_file_lock`
(`save_cache()`, `update_complete_cache()` →
`_merge_matched_into_cache_file()`, `fix_cache_format()`);
`find_match()` saves a copy of the cache taken under `_cache_lock`,
after releasing it. `export_lock` (a plain `Lock` in `__init__.py`) is
the exporter's: the scheduled update (`AutoStartTimer`) and a manual
export hold it for the whole run, and nothing that runs inside an
export asks for it again - `find_match()` did, to save the cache, and
a box's scheduled update hung for good at the first cached channel the
feed no longer had (every export after it refused until a reboot;
`tests/test_export_lock.py`).

**Curated EPG channel database** — a pre-solved matching path for
names that match the feed poorly (first made for Spain, Poland,
Turkey). `epg-channel-db/vavoo_channels_<cc>.json` in this repo maps
`channel name -> EPG feed id`, generated offline by
`generate_epg_channel_db.py` (dev-time script, run against a live
`vavoo_proxy` instance — fuzzy-matches Vavoo's live channel list
(`/channels`) against the guide the plugin itself reads (the proxy's
`/epg/<cc>.xml`; `--feed-url` takes another), using name-normalization
helpers shared with the runtime matcher via `epg_name_utils.py`, a
plain-Python module with no Enigma2 dependency so it can be imported
both on-box and off-box). `vUtils.py`'s `_load_curated_channel_db()`
downloads it from this repository (`CURATED_DB_HOST` = `UPDATE_HOST`,
where the workflow commits it - it read Belfagor2005's `HOST_MAIN`,
which the workflow never wrote) and caches it in-memory for 24h; a
curated id the country's feed does not have is not taken (the step and
`_try_promote_to_curated()` go through `_feed_spelling()`, as the steps
before it). A failed/empty fetch is
remembered too, but only for 60 seconds: `find_match()` asks for this on
every channel lookup, so not remembering a failure at all cost one
GitHub request per channel (or a full timeout each when GitHub is
unreachable), while a short TTL still lets a transient blip clear by the
next export. Every match (any step of the chain) gets a synthetic,
per-channel-unique service reference via
`unique_fallback_sref()` rather than a shared DVB tuple, so different
channels/countries can never collide in Enigma2's `eEPGCache` (which
indexes purely by the DVB tuple, ignoring the embedded stream URL) even
when they share the same EPG id. `.github/workflows/generate_epg_channel_db.yml`
regenerates this weekly (plus on-demand) on GitHub's own runners:
`tests/headless_proxy.py` starts the plugin's proxy there with Enigma2
faked (e2env, as the tests), its catalog from the network (Geil first:
no token), prints "READY n channels" and serves until killed; the
generator asks it at 127.0.0.1:4323 and the result is committed (also
after one country failed). It used to need a self-hosted runner beside
a box - none was online after 2026-10-12, so every run waited 24 h and
was cancelled (`tests/test_epg_db_workflow.py`).

**In-plugin programme info (`vUtils.py`'s `load_epg_guide()` /
`lookup_now_next()`)** — what is on a channel now and next, read
straight from the country's guide (through the proxy's
`/epg/<cc>.xml`, "EPG sources" above), no EPGImport involved. Two users, one
lookup, so they always agree: the Now/Next panel beside the channel
list (`NowNextPanel` mixin in `ui_base.py`, used by `vavoo` and
`VavooFavourites`; setting `cfg.list_epg`) and the player's OK overlay
(`Playstream2.get_current_epg()`, a thin wrapper). Rules that come from
the real files (measured, see the comment block above
`_EPG_GUIDE_TTL`):
- The files are 2 to 60 MB with up to 110 000 programmes. Never build
  one whole (`ET.fromstring()` did, and kept it: hundreds of MB on a
  box). `open_url_stream()` reads it compressed while it downloads and
  `_parse_epg_guide()` keeps only the programmes from 3 hours before
  load time to 24 hours after it (`_EPG_GUIDE_BEHIND` /
  `_EPG_GUIDE_AHEAD`, for the guide grid; measured: pl 11 MB, fr 6 MB),
  as tuples `(start, stop, title, description, category)` (the
  `<category>` texts joined by " / ", 60 characters at most, shared
  through a dict; read it with `vUtils.programme_category(p)`, which
  takes a tuple of four too - never unpack all five). One `EpgGuide`
  per country, reused for 6 hours
  (`_EPG_GUIDE_TTL`; a box paid 10-30 s of a core every hour before),
  three countries at most (`_EPG_GUIDE_KEEP`), one download at a time
  per country.
- Heavy loops in background threads (the guide parse, the matcher's
  feed-name scan, the proxy's guide streaming, `_install_catalog()`,
  `country_counts()`) call `_Breather().tick()` every turn:
  after 50 ms of work they rest 25 ms, never on the main thread. A
  new heavy loop does the same. While a stream plays they give way
  far more - 10 ms of work, 40 ms of rest (`_BREATHE_*_PLAYING`): a
  box's channels stuttered and its menus dragged after 1.90 (the 1.89
  had no guide inside the plugin). "A stream plays" =
  `vUtils.stream_playing()`: a `note_stream()` within `STREAM_WINDOW`
  30 s, from the proxy's `/vavoo` and `/file` (the player is back
  every ~10 s, bouquet channels outside the plugin too) and from
  `NOW_PLAYING` (`preview_play()`, `player_take()`,
  `player_give_back()`). Then the guides are not loaded ahead
  (`MainVavoo._preload_go_on()`), and the player bar fetches a guide
  that is not in memory only once the channel has played
  `Playstream2.BAR_EPG_WAIT` 10 s (`_bar_epg()` / `_bar_epg_due()`,
  the country meanwhile; zapping through starts no download) - what
  the user asks for (the OK overlay, the guide) is fetched at once.
  Every plugin thread gets a system
  name through `named(target, "vv-...")` / `vavoo_record.
  name_this_thread()` (seen in `top -H`; the proxy's request threads
  are "vv-http"), and `find_match()` logs any
  lookup over 1 s ("[EPG] slow match").
  `lookup_programmes()` / `peek_programmes()` give a channel's
  programmes between two times (`EpgGuide.between()`).
- Every entry carries its own UTC offset and the files mix them
  (`+0000`, `+0100`, `+0300`, `-0600`). `parse_xmltv_time()` applies
  it; `epg_clock()` shows box-local time. Ignoring the offset is only
  right for `+0000` files.
- Channel ids: exact id first, "same but for the dots" only as a
  fallback (`EpgGuide.channel_for()`), and never merge the two - the
  French file lists France 2/3/4/5 and Arte twice under ids that
  differ only in dots, with different time zones.
- Names: the feed writes accents, Vavoo's lists often do not
  (`_fold_accents()`); some titles arrive with character codes instead
  of characters (`_repair_guide_text()`).
- `preload_epg_guides(codes, go_on)`: `MainVavoo._schedule_guide_preload()`,
  once per opening, 15 s after the list is up, thread "vv-preload",
  `guide_countries()` (favourites' countries, most first, then the
  recently watched): at most 2, never one that would push another
  guide out (`_EPG_GUIDE_KEEP - 1`), never under `PRELOAD_MIN_FREE_KB`
  (200 MB available), stopped by `go_on()` when the player opens.
- `lookup_now_next()` can block (download, matcher): background
  threads only. On the GUI thread use `peek_now_next()`, which answers
  from memory or returns None. `NowNextPanel` waits for the highlight
  to stop moving, then uses one worker thread per screen that only
  ever handles the latest row.
- `_get_epg_feed_index()` (bouquet export, `find_match()`) reuses a
  loaded guide's channel list, and otherwise reads the same stream
  only up to the first `<programme>`.

**Lists and data (`vavoo_store.py`)** — the app's Repository /
Parental / Backup / Monogram / SearchText, all under `ENIGMA_PATH`
(`vUtils` calls `vavoo_store.set_paths(ENIGMA_PATH, PLUGIN_ROOT)`):
- Favourites: `vavoo_favourites.json` (`{"format", "version": 2,
  "favourites": [entry]}`), the list order = the user's order, new
  ones at the end, `"folder"` on the entry (no empty folders). A
  favourite is its address (`/vavoo?channel=<id>`);
  `repair_favourites()` re-finds one by name when a country's list
  loads; `reorder_favourites()` keeps the places of the favourites it
  is given (a folder's move swaps only that folder's channels).
  `favourites_by_country(entries)` = `[(country, [entry])]` (countries
  by their first favourite, "" last) is the order of the Favourites
  list with `cfg.fav_by_country` (on: a title row per country,
  `VavooFavourites._row_entry` maps rows to `favourite_entries`, UP /
  DOWN step over the titles, the player gets `_channel_rows` alone, a
  move stays in its country and MENU → Move this country moves a
  whole one) and of the favourites bouquet; `favourite_channels()`
  follows it. `on_favourites_changed(fn)`: called after each write
  (it only schedules). The plugin folder is deleted by every update (installer.sh,
  CONTROL/preinst): never keep user data there - `migrate_old_files()`
  (and both installers) move the old `vavoo_favourites.json` /
  `Favorite.txt` (now `vavoo_bouquet_list.txt`) out once; the old dict
  format is read as it is.
- Parental control: `vavoo_parental.json` (salted SHA-256 PIN, locked
  countries, `adult` / `settings` options, the wrong-PIN pause). Only
  `ui_pick.py`'s `ask_pin()` / `_require_parental_pin(...,
  channel_name=)` ask for it (the `VavooPin` pad); once entered all is
  open for 15 minutes (`is_unlocked()`, `/proc/uptime`) or until
  `MainVavoo.closex()` calls `relock()`. Adult = `ADULT_RE` on the
  name or category. Never in a backup, never touched by a restore.
- Backup: `VavooStream-backup-*.json` (`"format": "vavoo_e2_backup"`):
  `ui_settings.py`'s `BACKUP_SETTINGS` plus the lists; restore replaces.
- Factory reset (main list MENU → `MainVavoo.factory_reset()` →
  `ui_settings.ask_factory_reset()`): refused while a recording runs,
  the PIN first (`ask_pin()`: the reset removes it), Yes / No (No by
  default); then `factory_reset()`: thread "vv-reset"
  `factory_reset_files()` - `vavoo_store.factory_reset()` (every name
  in `RESET_FILES` + the old plugin-folder files, `relock()`), all
  Vavoo bouquets under `export_lock`, the logo folders (only ones
  named `.vavoo_logos` / `PICON_CACHE_DIR`), the tiles, pause
  leftovers, `release_guides()`, `forget_epg_matches()` - and on the
  GUI thread `reset_settings()` (each `cfg` element to its default but
  `RESET_KEEP_SETTINGS`: the statistics choice), the skin / icon
  caches, `restart_proxy_in_background(fresh=True)`; `MainVavoo` closes
  and `main()` opens again: the welcome. Kept: recordings, backups,
  M3U exports, logs. A new data file of the plugin goes into
  `RESET_FILES` (`test_audit.py` checks).
- `tile_path()` / `lock_path()` draw small PNGs into `/tmp/vavoo_tiles`
  at run time (no Pillow on a box), so they are not theme assets.

The settings-wide list screens (Choose countries, Parental Control)
are `VavooPickScreen`s: theme `pick` builder ("big" list metrics) or
`vavoo_pick.xml`; the PIN pad is the `pin` builder / `vavoo_pin.xml`.
`show_list()` takes `value=` (right-end text), `dim=` and
`value_icon=` (padlock); channel rows in a theme draw the initials
tile unless `cfg.logos` is on and a logo is cached. A country's
`vavoo` screen shows category rows first (`cfg.subcategories`, the
proxy's `channel_rows()` `category`); a category opens a new `vavoo`
with `category=` and the country's `channels=` (no second request).
`VavooSearch` closes with `(name, url, country, results, index)` -
callers use `play_search_result()`.

**Programme guide and reminders (`ui_guide.py`'s `VavooGuide`,
`_ReminderService`)** — the app's EpgGuideActivity: opened with INFO /
EPG in `vavoo` / `VavooFavourites` (closes with `("watch", index)`)
and from the player's options (`over_player=True`, `on_zap`). The grid
is two `GuideList` MultiContent lists (ruler, rows) whose entries the
screen computes (boxes with `backcolor`, `floor_half_hour()` window
rules of `EpgGrid`, 3 h across, `GUIDE_BACK` = 3 h, up to the guide's
end); only visible rows are looked up (peek, then one worker thread).
Skins: `vavoo_theme.guide_screen()` / `guide_classic()` (no XML),
`guide_metrics()`, `guide_colors()`, `e2_int()`. Reminders are
`vavoo_store` timers of kind "remind" (`vavoo_timers.json`; the
recordings' are kind "record", below); `REMINDERS` is started at session start
(`autostart()`) and by `MainVavoo`, ticks every 15 s, takes due ones
(`due_timers()`) and asks with `Tools.Notifications.
AddNotificationWithCallback`; "watch it" goes through `ACTIVE`
(player → `play_channel()`, main → `_open_channel()`, else the plugin
opens with `ACTIVE["pending"]`). The guide's RED (and REC) records the
highlighted programme - again: cancel / stop - its caption following
it (`_update_record_key()`, from `draw()`); EXIT / BACK close. OK on a
programme to come offers Remind me / Record / Watch; MENU is the app's key menu
(Now, `_programme_actions()` while the programme is not over,
Settings when not over the player). A locked row has no programmes,
so no actions.

**On now, alerts and series (2.00: `vavoo_rules.py`, `ui_guide.py`'s
`VavooOnNow`, `RULES`)** — the app's OnNowActivity / Themes.kt /
Rules.kt:
- `vavoo_rules.theme_of(category, channel, sub_category)`: sport,
  movies, series, news, kids, docs or None, from the guide's category
  words (`CATEGORY_WORDS`, any language, `fold()`ed), else the
  channel's (`CHANNEL_WORDS`); `is_adult()` keeps adult programmes
  out of On now. `rank_countries()` = `ui_guide.guide_country_names()`
  (favourites' and recently watched countries first, 3 at most, no
  hidden or locked one).
- Rules live in `vavoo_store` (`vavoo_rules.json`, `add_rule()` /
  `remove_rule()` / `series_rule()`, in the backup and `RESET_FILES`):
  "alert" (a text, action remind / record) or "series" (a channel's
  title, always record). `vavoo_rules.scan()` turns them into timers:
  the next 24 h, at most 12 per look, `done` keeps each programme
  given one (a cancelled timer is not set again).
- `RULES` (`_RulesScan`), ticked by `_ReminderService.tick()`: the
  first look `FIRST_AFTER` 120 s of uptime, then every 6 h, thread
  "vv-rules"; never while a stream plays, under `PRELOAD_MIN_FREE_KB`
  or with the proxy not ready (it waits for the next tick); `now()`
  (a new rule) looks at once. Rules are made in the search (MENU,
  `ask_alert()`), the guide (`_programme_actions()` "series") and
  Recordings (YELLOW; the rules listed first, OK / GREEN delete).
- `VavooOnNow` (a `VavooPickScreen`): the main list's `ONNOW_ROW` (with
  `cfg.list_epg` on) and MENU → On now; `on_now_rows()` (shared with
  the remote) collects in thread "vv-onnow", 40 rows at a time.

**The phone (2.00: `vavoo_web.py`, `vavoo_qr.py`, `ui_settings.py`'s
`VavooQr`)** — the proxy's handler asks `vavoo_web.handle(Request)`
(None = not its path):
- Favourites from the phone = the Android app's `FavTransfer` with the
  box as the receiver (the app needs no change): `open_transfer()`
  (Settings → Backup & help → Favourites from the phone, while the QR
  screen is open) gives a key of 16 hex characters; `GET /<key>` is the
  app's page (`intent://send?h=&p=&k=#Intent;scheme=vavoostream;
  package=com.qu4k3.vavoo;end`, `vavoostream://send?...`), `POST
  /<key>/favourites` its JSON (`parse_transfer()`, 4 MB at most): new
  favourites at the end, in the phone's order, with their folders, in
  one write (`vavoo_store.merge_favourites()`), answered `{"added",
  "received"}`; 404 / 413 / 400.
- The remote in the browser (`cfg.web_remote`, off by default;
  Settings → Connection → Show the remote's QR code): `/remote/<key>`
  (`web/remote.html`, texts from `_remote_texts()` put in as JSON with
  `<` / `>` escaped) and `/remote/<key>/api/<name>`; the key is in
  `vavoo_web.json` (`RESET_FILES`) until `new_remote_key()` (GREEN on
  the QR screen). What needs the screens comes from
  `ui_guide.register_web_remote()` (`vavoo_web.set_actions()`, at each
  `REMINDERS.start()`): play = `play_reminder()`, stop / zap the
  player, all on the GUI thread (`reactor.callFromThread()`); On now
  from the guides in memory only (`loaded_only`: never a download from
  the phone).
- The pages wear the box's theme (`theme` hook = `current_theme()`,
  read at each page; Prism when unknown): `vavoo_theme.web_look(theme)`
  (the Look as CSS variables via `css_color()`, Classic's from
  `_CLASSIC_WEB`; Halo's rows are its glass `panel`, `WEB_GLASS`, no
  blur) and `web_css()` (put at `/*LOOK*/`: the variables, `--bgimg`,
  the fonts as "vv"). `web/remote.html` writes no colour of its own
  (`test_web_remote.py` checks); the transfer page takes the colours.
  `/remote/<key>/look/<theme>/<part>` serves `web_files(theme)` only:
  a modern theme, part regular / bold / bg - names from the tables,
  never a path.
- Rules for a new route: the key on every path (`same_key()`), only
  from `is_private_address()` (403), every change a POST with the
  `X-Vavoo-Remote: 1` header (a page elsewhere cannot send it without
  a CORS preflight, which the proxy never answers); a channel is
  checked by its catalog entry (`_channel_facts()`: name, country,
  group), never the phone's words; nothing `is_channel_locked()` is
  listed or played - also while the box is unlocked; a recording is
  named by its file name in the folder, never a path; the page puts
  text in with `textContent` only (`test_web_remote.py` checks no
  `innerHTML`). Untested on a box: a real camera reading the code, the
  app sending.
- `vavoo_qr.matrix(text)` / `png(text, path, scale)`: byte mode, level
  M, versions 1-10 (213 bytes), the mask by its penalty; checked against
  zxing-cpp, OpenCV and segno when written (`test_qr.py` reads codes
  back as a phone does, no library). `VavooQr`'s skin is built
  (`vavoo_theme.qr_screen()` / `qr_metrics()`: the picture's side a
  whole number of pixels per module, in the theme's colours or
  Classic's), its picture drawn in `TILE_DIR` under a new name each
  time (Enigma2 keeps pictures by path) and deleted at the close.

**Recordings and Pause Live TV (`vavoo_record.py`, `ui_record.py`'s
`RECORDINGS`, `VavooRecordings`, `VavooRecordingPlayer`, `ui_player.py`'s
`Playstream2`)** — the app's Recorder / RecordingService /
RecordingsActivity / RecordingPlayerActivity / timeshift. Enigma2
records and timeshifts only DVB, so the plugin does it itself:
- `vavoo_record.Recorder(source, path, ...)`: a thread runs `ffmpeg
  -nostdin -i <address> -map ... -c copy -f mpegts pipe:1` and writes
  whole TS packets into the file (no re-encoding). `input_args()`
  picks a master playlist's best variant (only that one downloads;
  separate audio renditions: the master with `-map 0:p:<n>:v?/a?`).
  An ffmpeg that ends, or sends nothing for `STALL_SECONDS`, is
  restarted with `source(force=True)` (a fresh address) into the same
  file; the app's rule: 6 failures in a row and it gives up
  (`failure`). It stops at `stop_at`, `max_seconds` or under
  `STOP_FREE`. The index (`offset_for()` / `time_at()`) comes from the
  first video PES time stamp of each block written, one entry a
  second, continued across restarts and the PTS wrap; offsets are
  packet boundaries. Recordings keep `<file>.ts.vavoo.json` (atomic)
  and Enigma2's `.meta`; `list_recordings()` reads the folder (a
  record whose `.ts` is gone is deleted), `delete_recording()` takes
  the companions too. No Enigma2 imports.
- `RECORDINGS` (`_Recordings`) starts one per channel at most
  (`recording_of(url)`), with its own token (`resolve_own()`), into
  `recordings_folder()` (`cfg.record_path`, "" = Enigma2's
  `config.usage.default_path`), only with `ffmpeg` and
  `vavoo_record.MIN_FREE`, and only on a mounted disk
  (`usable_folder()` → `vavoo_record.on_disk()`: never the root file
  system - the internal flash, where a `/media/hdd` with no disk is a
  plain folder - nor tmpfs; the pause buffer too); the recorder's thread waits for the proxy
  (`wait_for_proxy()`: a box woken for a recording). They run whatever
  the plugin does; Restore refuses while one runs.
- Timers of kind "record" go off in `_ReminderService.tick()` at
  `alarm_time()` (start - 2 min), in standby too, until stop + 2 min;
  `get_next_wakeup()` returns the next one minus `WAKE_BEFORE` (Enigma2
  wakes the box from deep standby).
- Pause Live TV (`cfg.timeshift`): `Playstream2` overrides
  InfoBarSeek's `pauseService` / `unPauseService` /
  `playpauseService` / `seekFwd` / `seekBack`. States in
  `_shift_state`: None (live), "paused" (live paused, a `Recorder` of
  the plain `/vavoo?channel=` address - the shared token - into
  `pause_folder()`), "behind" / "behind_paused" (the buffer played via
  `/file?...&follow=1` with `file_stream_sref()`, the same service
  type as live). Moves (LEFT/RIGHT 10 s, << >> 30 s) change
  `_shift_pos` at once and reopen after 0.8 s (`_shift_seek`).
  `_shift_end()` (BACK, zap, close, the buffer's EOF) discards the
  buffer and replays `self.sref`; the proxy's stream count never
  changes for it (the buffer is not a stream of the player's). A new
  service sets `seekstate` back to play (`_seek_state_play()`).
  `pause_folder()`: Enigma2's timeshift folder, the recordings folder,
  else the local disk under `/media` with the most room
  (`media_mounts()`; both Enigma2 folders default to `/media/hdd`, a
  USB stick is `/media/usb`) - never a network share;
  `clean_pause_leftovers()` looks in the same places. The disks come
  from `/proc/mounts` (`vavoo_record.mount_points()`), never
  `listdir` + `os.path.ismount` (False for a link: an autofs
  `/media/usb`); network shares are told by their file system
  (`vavoo_record.NETWORK_FS`). No buffer (no
  disk / ffmpeg / start): `_shift_why` ("disk", "ffmpeg", "start",
  "stopped" - `SHIFT_WHY` texts) is said after "Paused" (bar or a
  message), because PLAY then resumes the live stream itself (after
  a longer pause, live). A buffer that stops while paused is kept
  when it holds 2 s or more (PLAY plays it, its EOF goes live), else
  deleted with "stopped". The start of the buffer plays from byte 0
  (its tables come before the index's first picture). Each step logs
  a `[Pause] ...` line.
- `VavooRecordings` (a `VavooPickScreen`, Settings → Recordings and the
  main list's `REMINDERS_ROW` row "Recordings (n)") lists timers then
  recordings; a recording of a locked channel needs the PIN
  (`recording_needs_pin()`). `VavooRecordingPlayer` plays a finished
  file directly (`eServiceReference(int(cfg.services.value), 0,
  path)`, Enigma2's own seeking) and one still recording through
  `/file` like the pause buffer; it lets go of a preview stream
  (`NOW_PLAYING.release_preview()`) and puts back only a non-plugin
  service when it closes.
- A FAT32 disk cannot hold a 4 GB file: `Recorder(max_bytes=
  vavoo_record.file_size_limit(folder))` stops a little before
  (`FAILURE_FAT`). A failed write is the disk, not the stream: `_pump()`
  raises `_DiskError` and the recorder stops at once (no new ffmpeg /
  address) with `FAILURE_SPACE` (ENOSPC), `FAILURE_FAT` (EFBIG) or
  `FAILURE_DISK` (EIO, read-only, a USB disk pulled out - `free_bytes()`
  then climbs to the empty mount folder on the flash, so the space
  check alone never notices). Records are read through
  `_clean_record()` (numbers as numbers, texts as texts, the file name
  for what is wrong) and written through `_as_texts()` (Python 2: UTF-8
  bytes beside unicode broke `json.dumps`). The logos go to a flash disk
  when there is one: `main()` runs `vUtils.set_picon_cache_dir(
  ui_record.logo_folder())` - the recordings' disk, else a
  `media_mounts()` one, that is local (not `NETWORK_FS`), on a disk,
  non-rotational (`vavoo_record.non_rotational()`: `/sys/block/<disk>/
  queue/rotational` is 0; unknown = no), writable, with `LOGO_MIN_FREE`
  200 MB: `<disk>/.vavoo_logos`, `PICON_CACHE_MAX_DISK` 64 MB. Never a
  hard disk (waking it holds the list while rows draw logos on the GUI
  thread); else `/tmp/vavoo_picons` (RAM) trimmed to 8 MB. Leftover
  pause buffers are deleted (`clean_pause_leftovers()`) each time
  `main()` runs (only those not written for `PAUSE_LEFTOVER_AGE`
  10 min: the player may be pausing meanwhile; its buffer,
  `_pause_paths_in_use()`, is asked again for each folder) - the logo folder, its trim, that and the old temp
  files in thread "vv-housekeep" (`housekeep()`: every disk and every
  logo, never on the GUI thread); the guide's load line carries
  `memory_note()`.
- `MEMORY_WATCH` (`_MemoryWatch`, ticked by `_ReminderService.tick()`,
  so it runs while the plugin is closed too) reads `/proc/meminfo` once
  a minute and logs "[MEM] " + `memory_note()` every 30 minutes, with
  "[CPU] 14 % of a core (30 min) - vv-guide 48.0 s, enigma2 200.0 s"
  beside it (`cpu_note()`: `vUtils.thread_cpu()` - `/proc/self/task/*/
  stat`, name and CPU seconds per thread - `cpu_by_name()`,
  `cpu_report()`). `LAG_WATCH` (`_LagWatch`, a 1 s eTimer started by
  `_ReminderService.start()`) logs "[PERF] GUI held up 1.8 s - busy:
  vv-guide 1.2 s, ..." when a tick comes `LAG_LATE` 1 s late, at most
  once a minute. Both count `vavoo_store.uptime()`, never the clock: a
  DM920 set its clock from 2021 to 2026 after the start ("GUI held up
  188396590.6 s", "(3139944 min)"). Below
  `MEMORY_LOW_KB` (100 MB available), at most every 10 minutes, it
  appends `vUtils.memory_report()` (memory, Shmem, Slab, the top 8
  processes by RSS from `/proc/<pid>/status`) to
  `/etc/enigma2/vavoo_memory.log` (survives the reboot an OOM ends in;
  kept to `MEMORY_LOG_MAX` 64 KB, whole lines) and releases the
  plugin's own memory: `vUtils.release_guides(keep=<the player's
  country>)`, `_icon_cache`, the logo cache down to 4 MB (only while
  it is in /tmp: `vUtils.picon_cache_in_ram()`).
- Logs: ffmpeg's to `/tmp/vavoo_record.log`, the rest to `vavoo.log`.
  The bar's glyphs are ❚❚ and ◀◀ (⏸ / ⏪ are missing from the fonts
  and from many boxes' fallback font).

**Notifications (`notification_system.py`)** — singleton
`HybridNotificationManager`, thread-safe (lock-protected), with a message
queue for messages sent before the UI is ready. `init_notification_system(session)`
must be called exactly once (from `MainVavoo`). Use `quick_notify(message, seconds)`
from anywhere, including background threads. `set_notify_skin()` (called
by `MainVavoo` via `set_notification_theme()`) gives it the theme's bar;
the window is rebuilt on the next `initialize()` when that changes.

**Stats (`vavoo_stats.py`)** — opt-out, anonymous-only startup/heartbeat
ping (session id + version + event type + timestamp, no PII). Toggle: config
menu → "Send Anonymous Statistics".

Runtime state/cache files live under `/etc/enigma2/` and `/etc/epgimport/`
on the box, not in this repo. Logs: `/tmp/vavoo.log` (plugin),
`/tmp/vavoo_proxy.log` (proxy). See README.md "Troubleshooting" for the full
list of cache/log file paths and their JSON schemas.

## Python 2/3 compatibility

Enigma2 images in the wild run either Python 2.7 or Python 3.x, so plugin
code (not the dev-only scripts) must keep working on both:
- `from __future__ import absolute_import, print_function` at the top of
  modules that need it.
- Guarded imports for stdlib moves, e.g.
  `try: from urllib.request import Request, urlopen \n except ImportError: from urllib2 import Request, urlopen`.
- `PY2`/`PY3` flags derived from `sys.version_info` (see `__init__.py`),
  used to branch on string/bytes handling.
- Optional third-party imports (`requests`, `HTTPAdapter`, `urllib3.util.retry.Retry`)
  are wrapped in `try/except` and checked for `None` before use, since not
  every box image has every package installed.
- Prefer `six`-free patterns already used in the codebase (manual
  try/except import shims) over adding new dependencies — `python3-six` is
  a declared dependency but used sparingly.

When editing plugin code, match this style: don't assume Python 3 only,
and don't introduce f-strings or other Python-3-only syntax into files that
currently avoid them (check the surrounding file for `.format(...)` vs
f-strings before choosing).

Python 2 traps found by running the plugin on a real 2.7 (each made a
screen crash or a lookup fail there, never on Python 3):
- `str.rjust/ljust/center(n, u"x")`: a unicode fill on a str is a
  TypeError - pad text (`row_number()`), not `str(n)`.
- A skin given to Enigma2 must be `str` (UTF-8 bytes) on Python 2: its
  parser (cElementTree) fails on unicode with a non-ASCII character
  (`read_classic_skin()` encodes; `vavoo_theme._esc()` keeps the built
  ones `str`).
- A plain literal with a non-ASCII character (`'ñ'`, `'→'`) is bytes on
  Python 2; mixed with unicode (`.replace()`, `in`, `.format()`) it
  raises. Use `u''` where the other side is text (vUtils' `ensure_str()`
  returns unicode on Python 2) - `decodeHtml()` failed on every name.
  The country / category separators (`GROUP_NAME_SEPARATORS`, "➾")
  are such literals: loop over `group_separators(text)` (or
  `literals_for(text, "➾", ...)`, both in `__init__.py`), which gives
  them in the text's own type - looping over the tuple made every
  catalog group and every `get_country_code()` call fail.
- Values from JSON files are unicode on Python 2, from `_()` and
  `to_string()` UTF-8 bytes: convert at the edge (`to_text()` in,
  `to_string()` out to widgets). A short ASCII value from a file that
  goes into byte-string text (a log line with "✓") is made a plain
  `str()` (`load_saved_catalog()`'s source).
- `vUtils.log()` builds its line as unicode (`u"[{0}] ..."`) and
  writes it as UTF-8 bytes on Python 2: a byte-string template with a
  non-ASCII message raised UnicodeEncodeError out of every module's
  `print()` - on images that keep Python's ASCII default codec the
  proxy stopped at its own "[✓] Ready" (`tests/test_log.py`,
  `tests/test_proxy_start.py` guard it).
- `"...{}".format(u"Memória")` on a byte-string template raises
  UnicodeEncodeError (the text is encoded as ASCII): a log line with a
  channel's or a group's name is a `u"..."` template with `to_text()` /
  `ensure_str()` arguments, or `%` formatting (`"%s" % u"..."` gives
  unicode) - a matcher line for an accented name ended its lookup.
- `urllib.quote(u"á")` raises KeyError: quote through
  `vavoo_proxy.url_part()` (UTF-8 first on Python 2) - 1.95's
  `channel_rows()` raised at the first source group with an accent
  (`grp:arabia:tv maná argentina`) and no country of such a catalog
  opened ("Could not load channels").
- `parse_qs()` gives UTF-8 bytes on Python 2 and the catalog's indexes
  are keyed by text: the proxy's `do_GET` decodes every query value
  (an accented group's `/vavoo?channel=` answered 404). Py2 tests:
  `tests/test_channel_rows.py`.
- What comes from the network or a JSON file is unicode on Python 2
  (`ensure_str()`), and DreamOS's `eLabel.setText()` refuses unicode
  ("argument 2 of type 'std::string const &'"), in `Label(text)` too:
  1.95's update popup got installer.sh's notes as they came, failed
  while Enigma2 built it, and Enigma2 went down (below). `to_string()`
  every text a widget gets; `test_every_key.py` (Python 2) checks
  `setText()` and `Label()`.

## Enigma2-specific conventions

- A screen that raises while Enigma2 builds it leaves no screen
  running: `Session.open()` has set the one in front aside
  (`pushCurrent()`, `in_exec` False), and the next `open()` raises
  "modal open are allowed only from a screen which is modal!" - in a
  timer on DreamOS, Enigma2 down (a DM920, at every opening while an
  update was out). Open what may fail - a popup with outside text, a
  fallback after it - through `ui_base.open_dialog(session, callback,
  screen, ...)`: False when it did not open, the error logged, and the
  screen set aside by that very call put back (`popCurrent()`). A
  timer's callback that opens screens catches its own exceptions
  (`_check_update_popup_tick()`).
- `onLayoutFinish` (and `onContentChanged`) entries must be bound
  methods (`self.x`): OpenATV and OpenPLi `exec()` any other entry in
  `Screen.createGUIScreen`, so a lambda / function / partial there
  crashes the screen as it opens ("exec() arg 1 must be a string,
  bytes or code object" - the Recordings, Choose countries and Parental
  Control crash). `onExecBegin` / `onClose` / timers take any callable.
- A `Screen` is a `dict`, and `Screen.doClose()` / `deleteGUIScreen()`
  call `self.items()`: no attribute of a screen may be named like a
  dict method (`items`, `keys`, `values`, `get`, `update`, `pop`,
  `clear`, `copy`...) - `self.items = [...]` in Recordings made every
  EXIT a "'list' object is not callable" crash on OpenATV 8.1.
  `test_audit.py` scans for it; `harness.make()` / `enigma2_close()`
  refuse it.
- `Screen.doClose()` ends with `self.__dict__.clear()`: every attribute
  of a closed screen is gone. So (ui_base's `CLOSED_UNTIL_OPEN`) a
  screen with work that comes back later - a thread, a
  `reactor.callFromThread()` / `callLater()` - has `_closed = True` as
  a CLASS attribute (mixins too) and sets `self._closed = False` first
  thing in `__init__`; `onClose` sets it True. That work reads
  `self._closed` before anything else of the screen (never
  `getattr(self, "_closed", False)` - False is wrong after the close)
  and keeps what it needs in locals. In a thread a miss was an error in
  the log ("'vavoo' object has no attribute '_closed'", the logo
  download); on the GUI thread one can take Enigma2 down.
  `test_closed.py` checks the class attribute on every class that uses
  `_closed`; `test_every_key.py` closes every screen as Enigma2 does
  (fresh and after each key) and runs what it left behind.
- Every `<widget name="X">` of a screen's skin must be a component the
  screen created in `__init__` (else SkinError on open), and every
  `<widget source="X">` must be `session.*` / `global.*` or one of its
  own; a component the skin does not name is harmless.
- Anything read from a file under `/etc/enigma2` (or a recording's
  record) may be broken or hand-edited: the loaders in `vavoo_store` /
  `vavoo_record` clean what they read (types checked, a bad entry
  dropped, a bad number replaced - `_clean_timer()`, `_number()`,
  `_clean_record()`), so no screen that shows them can fail on it.
- UI code imports from Enigma2 framework packages that only exist on real
  hardware/emulation (`enigma`, `Components.*`, `Screens.*` is implied via
  `Screen`, `Tools.Directories`, `twisted.internet.reactor`). These cannot
  be imported on a normal dev machine as they are: `tests/e2stub.py`
  fakes every one of them (any module / class / constant made up on
  demand), so the tests run the real plugin code. Static review (read the
  code, run linters) is still needed for what a fake cannot show (the
  look on a real box, real streams, the image's own behaviour).
- Translatable strings use gettext `_()`, domain `PluginLanguageDomain =
  "vavoo"`, path `Extensions/vavoo/locale`. New user-facing strings should
  be wrapped in `_()`, each a literal `_("...")` where it is written:
  `update_translations.py` finds only those, so a text handed to `_()`
  in a variable is never translated (2.00's phone pages; `test_audit.py`
  checks every `_()` call).
- Config options are declared via `Components.config` (`ConfigSelection`,
  `ConfigYesNo`, `ConfigSubsection`, etc.) — follow the existing pattern in
  `ui_base.py` (`cfg`) / `vavoo_config` rather than inventing a separate config
  mechanism.
- Skins are resolution-specific XML under `skin/{hd,fhd,wqhd}/`. If you
  change a screen's layout/widgets in `plugin.py` / `ui_*.py`, check whether the
  corresponding skin XML(s) need matching updates across all three
  resolutions.
- eTimers are connected only through `vUtils.timer_connect(timer, fn)`,
  and what it returns is kept beside the timer (`self.x_conn =
  timer_connect(self.x, fn)`, a list for several): DreamOS's eTimer has
  no `callback` list, and its `timeout.connect()` returns a connection
  that is undone as soon as it is dropped - the timer then never fires.
  Every timer of the plugin dropped it, so on a DM920 / Gemini 4.2 the
  country's channel list (`vavoo.cat()`, from its timer) stayed on
  "Loading ..." for ever, the splash waited for OK and the country
  list's retry never came. A timer made in a function is kept too (a
  global / module variable), or it is gone when the function returns.
  `test_audit.py` finds a raw `timeout.connect(` / `callback.append(`
  and a dropped result; `test_screens_open.py` builds every screen with
  `harness.DreamTimer` (DreamOS's: no `callback`, the connection held
  weakly) and `harness.dropped_timers()` names a timer that lost it.
- DreamOS: an `eListbox` (ConfigList, MenuList / `m2list`, the guide's
  lists) has no `setFont`, so a `font=` on a list widget makes the
  screen crash as it opens ("'eListbox' object has no attribute
  'setFont'" - Settings in a theme on a DM920 / Gemini 4.2). The
  Classic files that put a font on a list have a `_cvs` twin without
  it (`defaultListScreen`, `vavoo_config`, `vavoo_search`,
  `vavoo_pick`), loaded with `load_screen_skin(..., cvs=True)`, which
  on `IS_DREAMOS` also builds the theme with `cvs=True` where the
  builder takes it (`vavoo_theme.CVS_KINDS`: `config_screen()` then
  leaves the font out). `test_screens_open.py` checks every screen's
  lists on DreamOS.
- `defaultListScreen.xml` (and its `_cvs` DreamOS twin) is one skin
  shared by three screens: `MainVavoo`, `vavoo` and `VavooFavourites`.
  A `<widget name="...">` added to it must be created by all three,
  used or not (see `add_epg_panel_labels()` / `add_key_hint_labels()`;
  the theme list skin follows the same rule): a named widget the
  screen does not own is a skin error on current images and a crash on
  older ones. Positions are in the skin's own coordinates, measured on
  the background images (`skin/images/` for HD, `skin/images_new/` for
  Full HD, which WQHD scales by 4/3) - a user's screenshot may show
  the GUI scaled into the TV's safe area, so its pixels are not skin
  coordinates.
- Classic's backgrounds (Settings → Background, `cfg.back`: a
  `<choice>.png` in `skin/images*` is a choice, `BakP`): every
  background `<ePixmap>` of a Classic skin (list, Settings, pick, their
  `_cvs` twins) points at `<choice>_<W>x<H>.jpg` - opaque, of exactly
  the declared size (an alpha channel, or a picture Enigma2 cuts or
  scales, made the screens flicker on OpenPLi: 1.98) - drawn by
  `tests/make_backgrounds.py` for every choice and size. The skin
  files name Oktus's (the default); `apply_selected_background()`
  (`read_classic_skin()`) puts the chosen one in by the widget's size
  (`background_file()`: that .jpg, else `<choice>.png`, else the skin
  as it is) - a file per choice, as Enigma2 caches pictures by path.
  Nothing is copied into the plugin folder (the old `default.png`). A
  new background size or choice → run the tool again and commit
  the .jpg (`tests/test_background.py` checks every skin and choice).

## Translations

- Source of truth for translatable strings: Python `_()` calls in
  `plugin.py`, `ui_*.py` (and other modules) plus strings extracted from skin XML.
- `update_translations.py` (in the plugin dir) is the per-plugin updater:
  extracts strings, updates `locale/<lang>/LC_MESSAGES/vavoo.po` and the
  master `.pot`, auto-translates missing entries (with an on-disk cache),
  and compiles `.mo` files via `msgfmt`.
- `update_all_plugins.py` at the repo root is a generic wrapper that
  discovers every plugin with a `locale/` dir and runs its
  `update_translations.py` — currently only finds this one plugin.
- `xml2pot.py` pulls strings specifically out of skin XML files.
- CI (`update_translations.yml`, started by hand: `workflow_dispatch`)
  runs `update_translations.py` and commits the regenerated `locale/`
  files. **Don't hand-edit `.po`/`.mo` files**; edit the source string
  in the `.py`/`.xml` file instead and let that workflow (or a local run
  of `update_translations.py`) regenerate translations - a new string
  shows in English until then.
- `translation_cache.json` is a dev-tooling cache used by
  `update_translations.py`'s auto-translate step, not read by the
  runtime plugin, and not in the repository (`.gitignore`): a run
  makes it again.

## CI / linting (`.github/workflows/`)

Filenames don't always match their content — check behavior, not just the name:
- `pylint.yml` ("Python package") — actually runs **flake8** (`E9,F63,F7,F82`
  syntax-error gate, then a non-blocking full lint) across Python
  3.10–3.14, on push/PR to `main`.
- `flake8.yml` ("PEP8 Aggressive Check and Fix") — **auto-formats**: converts
  tabs to spaces, runs `autopep8 --aggressive --aggressive` repo-wide, and
  **commits and pushes the result directly to `main`** on every push. Be
  aware CI itself can reformat your code after merge.
- `update_translations.yml` — regenerates locale files when started by hand
  (see above).
- `autotag.yml` — watches `__init__.py` for changes; when
  `__version__` changes, tags `v<version>` and creates a GitHub Release
  with an auto-generated changelog from commit messages.
- `skin_consistency.yml` — runs `check_skin_consistency.py` on push/PR,
  failing the build if a widget's `name=` is missing from one
  resolution's skin XML but present in another.
- `tests.yml` — runs `tests/run_tests.py` on push to `develop` / `main`
  and on PRs: Python 3.10 and 3.13 (with ffmpeg) and Python 2.7 (the
  `python:2.7` container: every test but `PYTHON3_ONLY`).

## Tests (`tests/`)

Every test is a plain script run in its own process (exit 1 when a
check fails): `python3 tests/run_tests.py` (all, about 2.5 min;
`--quick` without the ffmpeg ones), `python2.7 tests/run_tests.py` (all
but `PYTHON3_ONLY`: the recording tests - Python 3's http.server /
urllib in fakehls.py, no ffmpeg in the container - and
`test_epg_db_workflow`; a new test runs on both, so write it for both:
`u""` for an expected text that is not ASCII, the harness's widget
`.text` is text, no `types.SimpleNamespace` / `builtins`), or one file
(`python3 tests/test_guide.py`).
Needs `six` and `requests`; the recording tests need `ffmpeg` /
`ffprobe` (skipped without them).
- `e2env.py`: the plugin package on `sys.path`, Enigma2 faked
  (`e2stub.py`), a throw-away data folder (`vavoo_store.set_paths`),
  the anonymous statistics off (`STATS_DISABLE_FILE` pointed at a file
  that exists - building `MainVavoo` would send the real ping), and
  `load_plugin()`, which returns a **view** of the screen modules:
  `plugin.X` finds X in plugin.py or a `ui_*.py`, `plugin.X = fake`
  replaces it in every one of them that has it (`patch()`). Tests never
  `import vavoo.plugin` themselves, so moving a function between those
  files breaks no test. Source-text checks use `plugin_source()` /
  `source_of()`.
- `harness.py` (most screen tests): fake `Label` / `ActionMap` /
  `eTimer` / `MultiContentEntry*` put into Enigma2's faked modules before
  the import, fake lists, `make(cls, ...)` (a screen built by its real
  `__init__`, widgets in a dict, Enigma2's `onLayoutFinish` rule
  checked), `run_layout()`, `Session` (records what opens), `MENUS`,
  `NOTES`, `check()` / `finish()`. `enigma2_close(screen)` closes as
  Enigma2's `doClose()` does (the `onClose` entries, the dict-name
  check, `__dict__` cleared - a missing attribute then raises, not the
  fake's made-up value); `own_close()` is the screen's own close /
  closex; `Pending().hold()` keeps the screen modules' reactor calls
  and threads to `run()` later.
- `test_every_key.py`: every action of every screen (Classic and a
  theme, lists filled and empty), every menu entry and every dialog's
  answers, from a fresh screen each time; on Python 2 also "widgets only
  get bytes". Then every screen closed as on the box (fresh, and after
  each key) and what it left running run against the closed screen. A
  new screen goes into its `SCREENS`.
- `test_keys_lib.py` simulates Enigma2's key dispatch with the images'
  own keymaps (`data/keymaps/`, GPL, copies - see its README).
- `draw_settings.py` (a tool, not a test: run_tests.py runs `test_*`
  only; needs Pillow) draws README's Settings picture,
  `screen/<theme>_settings.jpg`: the theme's own skin
  (`vavoo_theme.config_screen()`, Full HD, large text unless
  `--normal`) with the first rows of the real `createSetup()` and
  sample values by setting (`SAMPLE`; a row of `ConfigAction` shows
  "OK", a title its line) - a setting with no sample stops it with its
  name. Run it again when Settings' rows change (`--theme`,
  `--select`, `--clock`, `--out`).
- `make_backgrounds.py` (a tool; needs Pillow) draws Classic's
  backgrounds, `skin/images*/<choice>_<W>x<H>.jpg`, for each size a
  Classic skin declares (only the missing ones; `--force`: all).
- `probe_sites.py` (a tool) asks every Vavoo domain (vavoo.to, kool.to
  and the mirrors others name: huhu.to, oha.to, voltop.net, vavoo.net,
  kool.ws) and each Geil mirror what it answers today, with the
  proxy's own code: DNS, the channel index (`load_vavoo_index()`), the
  catalog API (`_load_catalog_site()`, a token from each ping), a
  resolve, the logo hosts, and the site's own page (its redirect -
  vavoo.to's goes to geil.to - or the "endpoints" its web app names:
  how new mirrors show up) - a table at the end. Each site alone
  (`alone()`: `index_sites` of that one site, no preferred play site):
  the proxy goes on to the next index site by itself, which showed
  vavoo.to's list under every domain. `.github/workflows/
  probe_sites.yml` runs it on GitHub's runners (a push to develop that
  changes it, or by hand); a box elsewhere may be answered otherwise.
  Before a site goes into `BASE_SITES` / `GEIL_SITES`, it answers here.
- `fakehls.py` serves a fake live HLS channel (segments made once with
  ffmpeg in the temp folder) for the recording / pause tests.
- Two checks need the real fr / pl guides (14 MB, not committed):
  `tests/epgdl/` or `$VAVOO_EPG_SAMPLES`; without them they are skipped.
- The harness keeps tests away from the real world: no real proxy from
  the screens (`run_proxy_in_background` / `restart_proxy_in_background`
  replaced in the screen modules and bouquet_manager; the proxy's own
  tests start it themselves - `test_proxy_start.py`, on a free port),
  nothing written into the plugin's skin, the saved catalog in the
  temp folder, `vUtils.EPGIMPORT_DIR` there too (never
  /etc/epgimport). `run_tests.py` fails when the tests leave any file of
  the checkout changed. Tests end with `e2env.exit_now()` (no Python
  shutdown: daemon threads writing to stdout made it crash now and
  then).
- A change in behaviour → change or add the test that covers it, and run
  the whole suite on both Pythons before committing.

There's no `requirements.txt`, `pyproject.toml`, or lint config file
(ruff/flake8 run with defaults) — don't add one speculatively.

**Practical implication for version bumps:** if you change
`__version__` in `__init__.py`, that alone triggers a tag + GitHub Release
on merge to `main`. Also update the version badge in `README.md`,
`Version:` in `CONTROL/control`, `version=` in `installer.sh`, and
`PV`/`PKGV`/`VER` in `enigma2-plugin-extensions-vavoo.bb` to keep them
in sync (they are not auto-synced) — the `.bb` recipe in particular
stayed at a placeholder `1.0` for a long time before this was noticed.

## Packaging / distribution paths

Three independent ways this plugin reaches a box — keep them consistent
when changing paths, dependencies, or version:
1. **ipkg/opkg package** — `CONTROL/control` + `CONTROL/postinst` /
   `preinst` / `postrm` shell scripts (built and published by
   `publish-ipk.yml` through `OwnerPlugins/upload`). No `Depends:`: the
   package is installed on DreamOS too (dpkg), where those names do not
   exist and the install failed (a user repacked it every version) -
   `Recommends:` lists them (`python3-requests`, `python3-six`,
   `ffmpeg`, `gstplayer`, `exteplayer3`, serviceapp: opkg installs them
   when the feed has them and only notes the ones it has not, dpkg
   ignores the line), and the postinst's `check_requirements` says
   what is missing (requests / six by import, ffmpeg, the players) with
   the command for the image (`opkg install` / `apt-get install`,
   `python-` names on Python 2). Neither script ever runs opkg / apt
   (their lock is held then; `test_audit.py` checks).
2. **Yocto/OpenEmbedded recipe** — `enigma2-plugin-extensions-vavoo.bb`,
   pulls from `git://github.com/OwnerPlugins/vavoo.git` branch `main`,
   depends on `ffmpeg gstplayer exteplayer3
   enigma2-plugin-systemplugins-serviceapp python3-requests python3-six`.
3. **Self-installer** — `installer.sh`, a curl/wget-friendly script users
   run directly on the box: detects OS flavor (DreamOS/OE/Debian) and
   Python 2 vs 3, installs `wget`/`requests`/`six` (and OE-only deps),
   downloads the `main` branch tarball of `OwnerPlugins/vavoo` from
   GitHub, and copies `usr/` into place, then prompts a reboot. Since
   1.90 it is Belfagor2005's version with a log
   (`/tmp/vavoo_install.log`, copied to `/home/root`) and a diagnostics
   section; before deleting the old plugin folder it copies an old
   install's `vavoo_favourites.json` / `Favorite.txt` into
   `/etc/enigma2`. After the copy, `COMPILE_CHECK` (a Python snippet
   in a shell variable, no single quote in it) compiles every plugin
   `.py` with the builtin `compile()` - never `py_compile`, which
   OpenATV 8.1's split Python 3 lacks (it reported "NON compila" for a
   good install) - skipping the repository's own tools (`TOOLS`:
   update_translations, translate_utils, xml2pot, ... - Python 3 only,
   never imported by the plugin); exit 0 / 1 (SyntaxError, named) / 2
   (not run). `test_audit.py` checks the download URL, that copy,
   `sh -n`, runs `COMPILE_CHECK` on the plugin and a broken folder with
   its own Python (CI: 3 and 2.7), and one version in all the places
   below.

Updates come from `OwnerPlugins/vavoo` too: `__init__.py`'s
`UPDATE_HOST` → `INSTALLER_URL` (the plugin's version check reads
`version=` from that installer.sh) and the curated channel database
(`CURATED_DB_HOST`). `HOST_MAIN` / `HOST_GIT` (still Belfagor2005) stay
for the EPG feeds and `data.json`.

All three assume the plugin always lives at
`usr/lib/enigma2/python/Plugins/Extensions/vavoo/` (or the `lib64`
equivalent) — don't restructure that path without updating all three.

## Making changes

- This is a single-branch-per-fork style repo (upstream:
  `Belfagor2005/vavoo`); work on the assigned feature branch and push there.
- Run `tests/run_tests.py` (Python 3 and 2.7) before committing. Beyond
  the tests, prioritize: (a) not breaking Python 2/3 import
  compatibility, (b) keeping the Screens and their skin XML in
  sync, (c) running `ruff check .` /
  `flake8 --select=E9,F63,F7,F82` mentally or via the CLI (Python itself is
  available in this environment even though `enigma`/`Components.*` are
  not) to catch syntax errors, undefined names, and obvious bugs before
  committing.
- `python -m py_compile <file>` is a cheap sanity check for syntax errors
  in files you can't otherwise import (anything pulling in `enigma`/
  `Components.*`/`Screens.*`).
- Don't hand-edit generated files: `locale/**/*.po`/`.mo` (regenerated by
  translation tooling/CI); `translation_cache.json` (the tool's cache) is
  not committed.
- Keep README.md's version badge, feature list, and API endpoint table in
  sync with real behavior when you change proxy endpoints, config options,
  or cache file formats — it's the primary user-facing documentation and
  is fairly detailed/current, so treat drift as a bug.
