# dsk: desktop audit (settings-app, widgets-app, hubgtk, eww, waybar, scripts)

## Bugs

### W1 Umlaut dots vanish in Share Tech Mono (hinting)  [P2] [S]
- Where: bin/theme (the heredoc that writes ~/.config/fontconfig/conf.d/60-hub-fonts.conf, around "60-hub-fonts.conf")
- Evidence: REPRODUCED. GTK4 test window in the sandbox, scale 1, fontconfig as shipped (hintstyle slight, fonthashint True, antialias on). Rendering "äöüÄÖÜß Ärger Öl Über":
  - 9pt: dots present but tiny. 10pt (13.3 ppem -> 13): the dots are GONE completely ("aouAOU", "Arger Ol Uber"). 11pt, 12pt, 13pt: dots 1 px and faint. Bold (700) is better.
  - Cause: the font's TrueType bytecode hinting. The dots are about 0.6 px at these sizes and the grid-fitting rounds them to 0 at some ppem (13) and to 1 weak pixel at others. It is not size, weight or antialiasing alone.
  - Variants tried (same text, same sizes): hinting=false (fontconfig) FIXES it: all sizes show clear dots, also 10pt. hintstyle=hintnone FIXES it, same. hintslight + autohint=true: still gone at 10pt. hintfull: still gone at 10pt. Gtk.Settings gtk-xft-hinting=0 / gtk-xft-hintstyle / gtk-hint-font-metrics=0 / antialias+rgba: no effect at all in the sandbox (no portal/gsettings schemas there; on the real machine these come from gsettings, not tested).
  - Other installed monospace fonts at 10-12pt (JetBrains Mono, IBM Plex Mono, DejaVu Sans Mono, Fira Code, DepartureMono): dots clear at every size. Share Tech Mono is the only weak one (small dots + thin stems). Ranking for clearest umlauts: DejaVu Sans Mono, JetBrains Mono, Fira Code, Plex Mono. (IBM Plex's ß looks like a ẞ/ʒ at small size; DepartureMono's ß looks like β.)
- Fix: keep the font, switch hinting off for it. In bin/theme, in the generated 60-hub-fonts.conf add
  `<match target="pattern"><test name="family"><string>Share Tech Mono</string></test><edit name="hinting" mode="assign"><bool>false</bool></edit></match>`
  (tested as target="pattern"; `hintstyle`=`hintnone` works the same). Better: write the match for whichever $ui and $mono is set, not only Share Tech Mono (other TrueType-hinted fonts may do the same). Optionally also `gsettings set org.gnome.desktop.interface font-hinting none` in theme (untested). Needs apps restarted; kitty does its own rendering. If the dots are still too light after that, bump the UI size from 11 to 12 (`font-name "$ui 11"` in bin/theme) or use weight 500 via CSS for body text.

### W2 Status line widens the settings window  [P3] [S]
- Where: config/apps/settings.py:96 `label("", "status")`, say() line 135
- Evidence: REPRODUCED. A failing action (look updates on in the sandbox) printed "Message recipient disconnected from message bus without replying (org.freedesktop.DBus.Error.NoReply)" and the window grew from 660 to about 750 px wide (the label has no wrap or ellipsis; up to 200 chars).
- Fix: `Gtk.Label(wrap=True, xalign=0, max_width_chars=60)` (or ellipsize END with a tooltip). Same in widgets.py:96.

### W3 GTK apps never follow a theme or font change  [P2] [M]
- Where: bin/theme lines ~283-291 (only waybar, kitty, tmux, mako, eww, nvim are reloaded), config/apps/hubgtk.py `reload_css`, learnapp.py `load_app_css`, bkmarkerkit.py `load_css`
- Evidence: CODE. hubgtk's docstring says the apps "follow a theme change (reload_css)", but reload_css is only called after a click inside the same app (settings.py `act(restyle=True)`) and at start. Nothing watches ~/.config/pal/current. Super+T, `theme nord` or `font ui X` from a terminal leaves every open settings/widgets/learn/bkmarker/day window in the old colours until restart. Also bkmarkerkit.load_css adds its provider and never removes it, learnapp has its own provider: a reload of hubgtk alone would not restyle them.
- Fix: in hubgtk add `follow_palette(callback=None)`: `Gio.File.new_for_path(~/.config/pal/current/eww.scss).monitor_file()` (the symlink target changes when the palette changes; also monitor `~/.config/pal/font`) with a 300 ms debounce, calling reload_css() plus a registry of extra reloaders (`register_css(fn)`; learnapp.load_app_css and bkmarkerkit.load_css register themselves and remove their old provider). Call it in each App.do_activate.

### W4 Every widgets-app click blocks the window for about 1 s  [P2] [M]
- Where: config/apps/widgets.py:28 `run()`, :112 `load()` (both subprocess.run on the main loop); bin/widgets:115 `apply()`
- Evidence: REPRODUCED (timing). `widgets move quote top` takes 0.73-0.99 s wall (0.45 s CPU) with a running eww daemon, 1.16 s without one. The window is frozen for that time per click (up, down, row, switch, spin button, swap), then `widgets app json` runs synchronously again (45 ms). `apply()` has no `timeout` on `eww update`, so a stalled eww (CLAUDE.md says it stalls at times) freezes the whole window until eww answers.
- Fix: widgets.py: use hubgtk.run_async for `act()` and for `load()` (state arrives in a callback, then fill_*); disable the row's buttons while one is running. bin/widgets: `timeout 5 eww update`. See also W9 (apply's cost).

### W5 `.up` / `.down` CSS classes colour GTK's own spin button arrows  [P3] [S]
- Where: config/apps/hubgtk.py css(): `.up {…ok} .down {…crit}`
- Evidence: REPRODUCED (widgets-app, OPTIONS): the spin button's − is red and + is green, because GTK gives its internal buttons the style classes `down` and `up`.
- Fix: scope the status colours: `label.up, label.down, label.warn, label.acc` (or rename to `.pos .neg`). Check learnkit/dayapp for uses on non-labels first.

### W6 Widgets overlap in the dashboard; SYSTEM's health line is not width-limited  [P2] [S]
- Where: config/eww/eww.yuck (w-system), widgets.conf (bottom-left + bottom)
- Evidence: REPRODUCED at 1600x900 with the default layout: the SYSTEM card (bottom-left) showed "bluetoothctl crashed 8x this week: coredumpctl list, then health seen" on one line about 480 px wide, running under MARKETS (bottom, 700 px wide, 280 px high), and MARKETS' lower rows are cut by the screen bottom. No place has any collision handling.
- Fix: :limit-width (or wrap with :wrap true :max-width) on the health and hosts rows; put a `:max-width` on place windows so bottom-left/bottom/bottom-right share the width (e.g. each window max 33% of the output); cap MARKETS rows (`opt markets rows`, default fits 900 px high).

### W7 Contrast: the dim colour (`mute`) is below 4.5:1 in four palettes, and dim text on a selected row is 2-3.6 in all  [P2] [S]
- Where: config/palette/{tokyo-night,solarized,rose-pine,nord}; hubgtk.css `.dim` and `row:selected`
- Evidence: computed WCAG ratios (all hint text, tooltips, "dim" labels, descriptions use mute): mute/bg: tokyo-night 2.8, solarized 2.5, rose-pine 3.4, nord 3.5, gruvbox 4.0, light 4.5 (ok), dark 5.3, catppuccin 4.4. mute/sel (selected rows, pressed buttons): 2.0-3.6 everywhere. Solarized: ok/warn on bg 3.0 and 3.0, accent on bg 3.4 (panel titles use bg on acc: 3.4). Other pairs are fine (fg 5.0-16.8, crit >=3.1).
- Fix (values that reach 4.5 on bg): tokyo-night mute 565f89 -> 7a83ad, solarized 93a1a1 -> 667474, rose-pine 6e6a86 -> 837f9b, nord 7b88a1 -> 909db6, gruvbox 928374 -> a49586, catppuccin 7f849c -> 8e93ab. Solarized: darken ok/warn/acc by about 15 %. For selected rows keep dim text at `fg` with opacity 0.8 instead of `mute`.

### W8 Bar polling: `custom/rec` forks every second for nothing  [P2] [S]
- Where: config/waybar/config.jsonc:151-157 (`"interval": 1`, signal 13)
- Evidence: MEASURED 16 ms CPU per run (13 ms wall), every second, all day, to print an empty line: about 1 s CPU per minute (1.6 % of a core), on battery too. The module already has signal 13, which `rec` sends at start/stop.
- Fix: `"interval": "once"` is not enough for the running counter; make `rec` send `pkill -RTMIN+13 waybar` every second only while recording (a small loop in the background process that exits with wf-recorder), and set the module to `"interval": "once"` + signal 13. Same idea for the other signal-driven modules.

## Efficiency

### W9 `widgets` apply: about 0.7 s of forks per change  [P2] [M]
- Where: bin/widgets:104-122 (`layout`, `apply`, `is_on`, `table`)
- Evidence: MEASURED `widgets move` 0.73-0.99 s wall, 0.45 s CPU (eww running). apply() calls `is_on` for every widget (each parses the conf, 18x) and `layout` for each of 9 places (each runs `table`, `sed|xargs` and awk): about 60 forks.
- Fix: parse the file once into an associative array / one awk run that prints all `show_*=` and `dash_*=` assignments, then one `eww update`. Target under 150 ms. (Also lets W4's window answer quickly.)

### W10 Polling cost of the bar (compact mode) and the panel  [P2] [M]
- Evidence: MEASURED CPU (user+sys) per run in the sandbox, with the interval from config.jsonc and what that makes per minute:
  | module | interval | CPU/run | per minute |
  | quick status | 10 s | 220 ms | 1.3 s (biggest) |
  | custom/rec | 1 s | 16 ms | 1.0 s |
  | net --bar (custom/vpn) | 10 s | not measurable (iwctl hangs without system bus); runs iwctl, ip, mullvad, tailscale status --json, jq every time | est. 0.6 s+ |
  | hp --bar (hosts#down) | 15 s | 66 ms | 0.26 s |
  | custom/load | 5 s | 23 ms | 0.28 s |
  | day session bar | 30 s | 105 ms | 0.2 s |
  | energy --bar (compact bar? only non-compact) | 30 s | 140 ms | - |
  | learn draftsbar | 60 s | 130 ms | 0.13 s |
  | learn nexttest | 600 s | 390 ms (1.2 s cold) | small |
  | computer bar / awake / vault / focus | 5-30 s | 9-14 ms | about 0.5 s together |
  Total about 4-5 s CPU per minute (about 7 % of one core) continuously, plus waybar's own cpu 2 s / memory / temperature 5 s and `clock#time` every second.
  Eww while the dashboard shows: `widgets data system` 5 s (90 ms CPU, includes `sleep 0.3`), `widgets data music` 3 s, markets 1.1 s wall every 5 min (network), study 450 ms every 2 min. Side panel open: `quick json` every 5 s costs 410 ms user + 260 ms sys (0.67 s) = 13 % of a core while it is open.
- Fix, in order of gain: (1) `quick status`: read bluetooth through one `bluetoothctl` call (it runs `show` and `devices Connected`), replace `powerprofilesctl get` (a 100-190 ms Python start) with reading `/sys/firmware/acpi/platform_profile`, `makoctl mode` and `notifs count` only on signal; best: make status event-driven (`pactl subscribe`, `bluetoothctl` and sway events send RTMIN+11) and `"interval": 60`. (2) rec: W8. (3) `quick json`: `khal list` 234 ms and `defaults`-like calls are the bulk; cache khal for 60 s (as `cached 60 …` in bin/widgets), read `upd json` and `look json` once, drop the 5 s repoll to 10 s or poll only the changing keys (vol, bright, media). (4) `net --bar`: replace by reading /proc/net and `ip` only; query mullvad/tailscale at most every 60 s via a cache file. (5) `powerprofilesctl get` appears in 3 places (custom/power-profile interval 3 s in the non-compact bar = 100+ ms every 3 s): use the sysfs file.

### W11 settings json takes 0.95 s CPU (1.9 s wall under load) after every click  [P2] [M]
- Where: bin/settings json (called from settings.py `load()` after each `act()`), config/apps/settings.py `build()`
- Evidence: MEASURED `settings json` 1.87 s wall / 0.95 s user. Parts: defaults json 0.40 s, look json 0.23 s, powerprofilesctl 0.19 s, day wind json 0.12 s, font list + font list --mono 0.18 s, upd json 0.07, apps list 0.06, feature list 0.03. Every one of these is run again after each switch, and all five pages are rebuilt (incl. 49 font preview buttons that only exist for one font kind).
- Fix: `settings json <tab>` returns only the active tab's data (look: palettes, walls, look, fonts; apps: defaults, apps; system: upd, wind, features, sys; desktop: look, widgets, muted; help: setup). Rebuild only that page; keep a cached font list (it changes only on install). `defaults json` 0.4 s should be cached too (mimeapps.list mtime).

### W12 `quick` opens the panel after the full state is built (0.96 s)  [P3] [S]
- Where: bin/quick `""` case: `eww update quick="$(json)" notifs="$(notifs json)" … && popup open quick`
- Evidence: MEASURED `time quick` = 0.96 s with a warm daemon, 1.4 s with a cold one (the cold path also does `eww daemon; sleep 0.3` and then eww update may race the daemon). The popup shows nothing until `quick json` (0.7 s) is done.
- Fix: open the popup first with the initial values (the defpoll `:initial`) and update the state when ready; or refresh only the fast keys first. Replace the fixed `sleep 0.3` with `until eww ping; do sleep 0.05; done` (max 3 s).

## UI

### W13 Five GTK apps, three looks  [P3] [L]
- Evidence: REPRODUCED (one screenshot each). Window sizes: settings 660x860, widgets 1150x760, day 1000x720, learn 1240x820, bkmarker 1320x840. Styles:
  - settings, widgets, day: orange bold uppercase mono headings (PALETTE, SHOWN, TODAY), flat outlined buttons with the palette radius, segmented tab row (StackSwitcher / own buttons).
  - learn, bkmarker: sidebar nav with letter-spaced dim group labels (STUDY, LIBRARY), brand header, tiles with big numbers, pill chips, soft panels (mix of bg and fg), 9-10 px radius that ignores `look corners`.
  - Heading colour is the conflict: orange `.head` in three apps, dim `navgroup`/`section` in two. Radius: `$radius`/corners in hubgtk, hard-coded 9-10 px in learnapp/bkmarkerkit CSS. Three CssProviders (hubgtk, learnapp.app_css, bkmarkerkit.css); the comment in bkmarkerkit.css() already says the rules are copied.
- What hubgtk should share (move out of learnapp/bkmarkerkit/dayapp): `tile`, `pill`, `section` (learnkit), `.side/.navgroup/.brand/.navkey` sidebar rules, panel/tile colour mixes (`mix(bg, fg, 0.06/0.14/0.035)`), a `scrolled()`, `in_thread()`/`run_async` (bkmarkerkit has its own `in_thread`), `follow_palette()` (W3), `Window` base with default size from the monitor (see W14), Escape-to-close and the "closes on Super+key again while focused" logic that settings.py implements in do_activate (day/widgets lack it). Make `look corners` apply to the tiles/pills (CSS radius from palette()['radius']).

### W14 Window sizes do not adapt  [P3] [S]
- Where: settings.py:62 default 640x820, widgets.py:36 1150x760, learn 1240x820, bkmarker 1320x840
- Evidence: CODE/REPRODUCED at 1600x900: settings is 860 high, content cut with a bottom edge at 835 px and the status line not visible. On a 1366x768 laptop the fixed heights exceed the screen.
- Fix: in hubgtk a `fit(win, w, h)` that takes the output geometry (Gdk.Display monitor) and uses min(w, 0.9*monitor_w), min(h, 0.9*monitor_h).

### W15 Settings: keyboard use and labels  [P3] [S]
- Where: config/apps/settings.py
- Evidence: REPRODUCED. Focus starts in the search entry, so typing a letter searches; Tab goes search -> 5 tab buttons -> content, i.e. about 7 Tab presses to reach the first switch; no Ctrl+1..5, Ctrl+Tab or Ctrl+F. The wind-down rows are labelled just "from" and "Fri, Sat" (which days is "from"? school nights, Sun-Thu). The side panel in the dashboard (quick) is a fixed 830 px tall with about 370 px empty under "all settings" at 1600x900.
- Fix: Gtk.ShortcutController: Ctrl+1..5 and Ctrl+PageUp/Down switch the stack, Ctrl+F or "/" focus the search; focus the first page content at start. Relabel "Sun-Thu start" and "Fri, Sat start". Let the quick panel height follow its content.

## Features

### W16 Cap the dashboard to what fits  [P3] [M]
- Evidence: W6. `widgets` knows places but not the screen. Add `widgets check`: for each output list overlapping places (compare card sizes from eww `get-window-geometry` or an estimate of rows x 18 px) and show a warning line in the widgets app status when two widgets overlap at the current resolution. Small, avoids the next overlap after the user adds a field or a row.

## Checked and fine
- settings-app: all five tabs open and render, search jumps to the right tab, tab choice remembered, scroll position stays after a switch is toggled and the page is rebuilt, keyboard focus stays on the toggled switch after the rebuild (space twice toggled twice), Escape closes, busy flag stops signals during the rebuild.
- widgets-app: left list, fields, options, preview all show real data; preview loads async with a generation counter; file monitor debounce works.
- Palettes: fg/bg >= 5.0 in all eight, crit/bg >= 3.1, ok and warn fine except solarized.
- `widgets data` for every widget returns in under 120 ms except system (0.4 s wall, mostly `sleep 0.3`), markets (network), study (0.45 s), agenda (0.27 s).
- Side panel: opens, Escape/popup state works, sliders and buttons render, no missing data errors with no player and no notifications.
- Wallpaper dashboard: all 14 visible widgets render, dark palette contrast is good, long calendar titles are not cut incorrectly.

## Not tested
- Waybar itself (no run of `waybar`, only the config and the scripts' cost), the notification list, calendar popup, connect (wifi/bt/audio lists), osd, overview, mkt over the network, aiuse with a real session: no system bus, no a11y bus, no notification daemon and no network in the sandbox; I only timed those commands.
- The real machine's gsettings font-hinting and portal values (no schemas in the sandbox), so the GTK-side hint settings could not be compared; the fontconfig fix in W1 is what was verified.
- Every palette's rendering in each app (only contrast numbers for all, screenshots for dark); `theme` on a real sway (it takes 2-3 s here).
- Light palette in the GTK apps, apps-tab dropdowns, mode buttons, fix buttons that open kitty.
