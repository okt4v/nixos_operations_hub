---
name: ophub
description: What to know about ophub NixOS — what it is, where things live, the rules, how to test and apply changes. Use for any change to the ophub repo (modules/, home/, hosts/, config/, bin/, users/, installer, docs), and on a machine running ophub for any request to install, configure or fix something on the system (apps, features, services, settings, key bindings).
---

# ophub NixOS in short

A NixOS distribution as a flake. **First check which machine you are on:**
`grep -q "ophub NixOS" /etc/os-release`.

- **Yes: this machine runs ophub.** The repo is at `hub.dir` (`~/tec/nix`) and *is* this system.
  Every system change goes into the repo, never imperatively (`nix-env`, `nix profile`, editing
  `/etc`): an app is a line in `hosts/<host>/apps.nix` (catalog `home/apps.nix`, `hub apps on <name>`),
  an optional part a feature flag (`hub feature on <name>`), anything else a module or the host file.
  Dotfiles in `config/` are live: edit and reload, no rebuild. Then apply: `hub test` (until the
  next reboot) to try, `hub switch` to keep, `hub rollback` if it went wrong, `hub boot` if a failed unit stopped a switch before it became the boot default; `hub diff` shows what
  a switch would change. `hub health`, `hub doctor`, `hub status` tell you how the machine is
  (`health` also names a stopped `day watch` and a failed or late `hub restore-test`, the monthly backup check).
- **No: this is only the workbench** for developing ophub. Never `nixos-rebuild`/`hub switch` it,
  and do not read its `/etc/nixos`, services or packages as facts about ophub. Try changes in VMs (below).

## Where things are
- `flake.nix`: every `hosts/<host>/` is a system, a workstation also `<host>-base` (what the installer
  writes; `modules/first-boot.nix` builds the full system on first boot). Base imports: `modules/workstation.nix`. `hosts/<host>/default.nix` imports
  `modules/workstation.nix` with `features.nix` (on/off flags), sets `hub.user`, `hub.disk`, hardware quirks.
- `modules/` one concern each; `workstation.nix` maps feature flags to modules. `home/` Home Manager.
- `users/<login>.nix`: everything personal (fields in `modules/user.nix`). Read `config.hub.user`
  (`osConfig.hub.user` in home/); never hardcode a user name, home path, email or server.
- `config/` dotfiles linked live (no rebuild); `bin/` scripts on PATH; `justfile` = `hub <recipe>`.
- `logo/` the logo (the hub: six nodes wired to an amber centre); `modules/branding.nix` + `pkgs/ophub-logo.nix`
  put it before the desktop, `theme` writes it in each palette's colours (bar `look logo`, from `ophub-small.svg`, a pixel-grid copy: change both; wallpaper while none is chosen).
  Every hub app is in the launcher as "hub <Name>" with its icon `logo/apps/hub-<name>.svg` (`home/desktop.nix`): a new app gets both.
- `hosts/iso/` the installer ISO; `hosts/iso/hub-install.sh` the installer TUI.
- `docs/GUIDE.md` (user guide; `hub docs` renders it with every key and command), `docs/INSTALL.md`.

## Rules
- New optional thing: a flag line in `hosts/dev-hub/features.nix` (`name = false; # description`,
  sed edits that shape), a module, a row in the GUIDE features table. Needs secrets/keys at
  first boot? Add it to the installer's `later=` list.
- New script: `bin/`, shellcheck-clean, a `justfile` recipe if it is an operation, a `has`/`ok` line in `bin/selftest`. Its header usage lines (`#   name sub|sub <value>   what`) are its Tab completion too (`config/zsh/complete.py`).
- Colours only from `config/palette/<name>`, fonts only from `font`, effects and on/off switches of
  the desktop only from `look` (`theme` writes all three into each app's file). A theme
  (`config/themes/<name>/`, `theme use`, `theme back` undoes it, window hub Themes) only bundles those three and a wallpaper.
  The shape of bar, popups, apps, gaps is the style (`look style`, `config/styles/<name>/`), not the palette. A new desktop
  extra gets a `look` switch and a row in the settings window, so it can be turned off. The bar's
  right side is written by `theme` into the palette's `bar.jsonc` (`look compact`), not in `config/waybar`. Two bars: the full one on
  one screen, a small one on the others (`bars`, `look onebar`); the modules are in `config/waybar/modules.jsonc`.
- Updates are never automatic: `upd` only reports (bar "update", side panel, settings); a click runs
  `hub pull` + `hub switch`. `system.configurationRevision` (flake.nix) is how it knows the running commit.
- eww clicks run through a shell: pass numbers or ids only, never names that come from outside
  (SSIDs, device or app names; see `bin/connect`, `notifs mute`). mako takes `include=` only before
  its first `[section]`; anywhere else it rejects the whole config and shows nothing.
  `learn` (study, German always with ä ö ü ß, also in names: cards with FSRS, daily plan, `claude -p` tutor tools, free models for easy tasks via `router.py`, `learn brief` for the `school` skill) is Python in `config/learn/`
  behind `bin/learn` (newer commands in `more.py`, the Practice page's steps in `practice.py`, formulas in `formulas.py`, the numbers in `stats.py`, tests, timetable and goals in `planner.py`, WebUntis (timetable, homework, exams; read only) in `untis.py`, eduvidual (courses, files, assignments; read only) in `edu.py`, topic lists and test preparation from all of it in `classroom.py`, choosing the Matura subjects in `matura.py`, the abschließende Arbeit (in its own folder; Claude asks there, never writes) in `aba.py`, its reader and data viewer over `pdfs.py` and `tables.py`, school ones in `school.py`, digi4school books and the conversation about them in `books.py`); data in `~/doc/learn`, append-only logs per device; its window is `learnapp.py`.
  `computer` (Claude uses the screen, feature `computeruse`, skill `computer`) works only while the user switched it on; Python in `config/computer/`, `hub test-computer` checks it on a headless sway.
  `ai` (`hub ai`: OpenCode with a local llama.cpp model) takes its models from `config/ai/models.json`.
  `aiuse` (AI use and limits, the `ai` widget) is `config/ai/usage.py`; OmniRoute is feature `freeai`.
  `bkmarker` (the link library: search by words and meaning, its window `bkmarkerapp.py`) is Python in `config/bkmarker/` behind
  `bin/bkmarker`; data in `~/.local/share/bkmarker`; `bkmarker test` checks it, `BKMARKER_DIR` points it at a trial copy.
  `day` (the day manager: study sessions in a week plan, reminders and habits (`sessions.py`, data in `~/.local/share/hub/day/plan.json`), today's things (no limit), evening close, hours, screen time, wind-down; window `config/apps/day*.py`) is Python in `config/day/` behind `bin/day`; `day test`
  checks it; after a change restart its watcher: `swaymsg exec day watch`.
  `nspire` (the TI-Nspire CX II over USB, feature `nspire`) is Python in `config/nspire/` behind `bin/nspire`; `nspire test` checks it; Claude never installs an OS on the real calculator. C++ and C programs for it: `hub new ndless`.
  The phone link (feature `phone`) is KDE Connect, patched in `modules/phone.nix`, with our own RemoteDesktop portal for sway
  (`modules/phone-input.py`); on untrusted wifi `net-trust` (`modules/network.nix`) blocks its ports; it forces Mullvad only in `mode travel`, and Tailscale traffic is let past Mullvad there.
  The settings, themes, widgets, learn, bkmarker, day, nspire and mdview (Markdown viewer, `mdview <file>`) windows are GTK 4 apps in Python (`config/apps/`), not eww.
  They share one kit, `hubgtk.py` (look, `Sidebar`, Escape in steps, `fit`, `page_keys`, `run_async`; open windows
  follow `theme`/`font`/`look`); they run the hub commands and read their JSON, never on the main loop.
  eww windows get no keyboard: a popup that should close on Escape/q opens and closes through
  `popup open|shut <name>` (sway mode `popup`; it tracks what is open itself, never `eww
  active-windows`, which lags while the daemon is busy). Scripts run by user timers call hub's own `look` by path
  (`$hub/bin/look`): util-linux has a `look` too.
  Update `docs/GUIDE.md` in the same change; a new script's header comment is its entry in `docs` (reference).
- `git add` new files (nix ignores untracked ones). Commit and push every change; never an AI as (co-)author.
- `ponytail:` comments mark deliberate shortcuts with their upgrade path.

## Testing (VMs; need KVM)
- `hub check` (eval, shellcheck, ruff, `day`, `bkmarker` and `learn` tests), `hub test-apps` (every app window on a headless sway; after touching `config/apps`; `data`: every page, in `bin/sandbox` with a copy of the real home), `bin/check-tools` (small tools with invented data; every sway binding needs a comment line directly above it), `hub test-configs` (every config the installer can write; after
  touching modules or the feature list), `hub test-tools` (dev-hub VM + `hub selftest`; after
  touching bin/ or config/), `hub test-install [whole|dual|replace|tui|fresh|desk]` (real installer,
  remote unlock, `whole` also hibernate, `desk` the two-stage desktop install (push first);
  after touching the installer, disk, boot, first boot).
- On an ophub machine, `hub test` then `hub switch` applies the change for real (after the checks above that fit).
- `hub iso` builds the installer image into `iso/`.
- Tools like `just`, `pandoc`, `shellcheck` may be missing on the workbench: `nix run nixpkgs#<tool>`.
- Desktop UI (eww, waybar, swayfx) on the workbench: a headless swayfx (`WLR_BACKENDS=headless
  WLR_RENDERER=gles2`) with its own HOME, XDG_RUNTIME_DIR (short path) and `dbus-run-session`,
  screenshots with grim. The test seat has no pointer: use one long-lived virtual pointer
  (wlr-virtual-pointer), not wlrctl. Without a sound server or bluez, waybar's pulseaudio and
  bluetooth modules hang the bar there: test `look compact` (which has neither) or drop them. `theme` repoints `config/eww/pal.scss` and
  `config/waybar/pal.css`: point them back to `~/.config/pal/current/...` afterwards.

## Keep this skill current
This file is the short version of the project. When a change makes something here wrong or adds
something every future change must know (a new top-level directory, rule, test or command),
edit this file in the same commit. Keep it short: details belong in CLAUDE.md, the docs, and a subsystem's own
`config/<name>/CLAUDE.md` (learn, day, bkmarker, computer, eww, apps, nspire): read that one before changing the subsystem.
