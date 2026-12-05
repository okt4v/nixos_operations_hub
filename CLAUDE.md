# ophub NixOS

ophub = operations hub. Display name "ophub NixOS" (`system.nixos.distroName`, set in `flake.nix`); lowercase `ophub` in file names. The command stays `hub`.

Flake for the user's machines. Lives at `~/tec/nix` on an installed host (`hub.dir`).

Which machine is this? If `/etc/os-release` says "ophub NixOS", it runs this repo: change the repo, then `hub test` / `hub switch`. Otherwise it is only the workbench: test in VMs, never switch it. The short version of this file is the skill `.claude/skills/ophub/SKILL.md` (linked into `~/.claude/skills` on every ophub machine, so Claude has it everywhere there); keep it current in the same commit.

## Layout

- `flake.nix` — every directory in `hosts/` is a `nixosConfiguration`; a workstation host also gets `<host>-base` (the small system the installer writes; its first boot builds the full one)
- `hosts/<host>/default.nix` — imports `modules/workstation.nix` (the shared desktop: modules by feature flag, wifi, `hub vm`) with its `features.nix`, plus hardware quirks only; `features.nix` — on/off flags (`hub feature`); `apps.nix` — optional apps (`hub apps`, catalog in `home/apps.nix`); `hardware.nix` generated
- `modules/` — system modules, one concern each (core, desktop, keyboard, dev, lab, play, network, snapshots, backup, secrets, boot, power, meetings, minutes, mail, phone, fresh-root, user (`hub.user`), hibernate, disk-health (scrub, SMART), extras (small flags), ai, hack, disk (whole disk or `hub.dualBoot`), remote-unlock, home-manager, workstation)
- `home/` — Home Manager (shell, desktop, dev, apps, dirs, palette, calendar, finance)
- `config/` — dotfiles, **linked live** into `~/.config` (edit + reload, no rebuild). Exception: `config/kanata` needs a rebuild
- `bin/` — scripts, live on PATH; `hub` is a fuzzy menu over the `justfile`
- `users/<login>.nix` — everything personal (login, name, email, git, ssh keys, mail servers, weather); a host picks one with `hub.user = import ../../users/<login>.nix;` (fields: `modules/user.nix`). Never hardcode a user name, home path or personal value elsewhere: read `config.hub.user` (`osConfig.hub.user` in home/)
- `templates/` — project templates for `hub new`; `secrets/` — sops secrets; `docs/INSTALL.md`

## Conventions

- Repo folders and files use full names. Only the **home directory layout** uses short names (`doc dev dl tpl med ent hkng dat tec fin vlt`, see `home/dirs.nix`)
- A host's optional parts are flags in `hosts/<host>/features.nix` (one `name = true; # description` per line; `bin/feature` edits it with sed, so keep that shape). `hosts/<host>/default.nix` turns a flag into a module import or an option. New optional feature: a flag there, a module in `modules/`, a row in the GUIDE table
- Other options: `hub.dir`, `hub.disk`, `hub.keyboard` (xkb layout for console, initrd, sway), `hub.net.trusted`, `hub.focus.sites`, `hub.backup.*.repo`
- Project libraries go in the project's devshell (`templates/`), never in system packages
- Colours come from `config/palette/<name>` (eight values; `theme apply` regenerates the per-app files; generated palettes such as `wallpaper` live in `~/.config/pal/palettes/`), fonts from `font` (`~/.config/pal/font`, written into the same files as `$font`/`$mono`), effects and switches from `look` (`~/.config/pal/look`: swayfx blur/shadows/dim/corners in the palette's sway.conf, `$glass`/`$radius` in eww, the bar's workspace format in `bar.jsonc`, swaylock, GTK/Qt colours); do not hardcode any of them elsewhere in `config/`
- Every desktop extra can be switched off: a `look` switch (name, default, header line in `bin/look`), read by the script or written by `theme`, and a `sw` row in the settings window
- New script: add to `bin/`, add a recipe to `justfile` if it is an operation, keep it shellcheck-clean
- New mode: `config/mode/<name>.sh` with `up()` / `down()`; helpers `on`, `pp`, `dnd`, `running` come from `bin/mode`
- `docs/GUIDE.md` is the user guide: update it in the same change whenever a command, key binding, mode, template or workflow changes
- Commit every change (and push to `origin`); never list an AI as author or co-author
- `ponytail:` comments mark deliberate shortcuts and their upgrade path

## Commands

- `hub switch` / `hub test` / `hub rollback` / `hub update`; `hub pull` (`git pull --rebase --autostash`: an installed machine always has staged or edited files of its own, so a plain `git pull` refuses)
- `upd [json|bar|fetch|log|run]` (`hub upd`) — is this machine behind the repo (new commits on the remote, or the running system built from an older commit than the checkout, read from `system.configurationRevision`)? It only reports: "update" in the bar ("switch" when only this machine's own commits are unapplied), the side panel, settings; `hub switch|test` run `upd mark`, which records the files the running system was built from; `upd run` = `upd log` (the new commits), then on Enter `hub pull` + `hub switch` in a terminal. Never make updates automatic. An hourly user timer runs `upd fetch`
- `hub feature [list|on|off <name>]` — feature flags of this host; `hub apps [list|on|off <name>]` — optional apps (same script, `HUB_FLAGS=apps`)
- `hub selftest` — read-only check that every `bin/` tool runs and has its programs; run it in `hub vm` after changing tools
- `hub status` (overview), `hub doctor` (open setup steps), `hub health` (problems), `hub diff` (what a switch would change)
- `widgets list|on|off <name>|show|hide|pos top|bottom` — wallpaper dashboard; state in `config/eww/widgets.conf`
- `theme [name|apply|list|wall <img>|wall-palette]` — the theme manager (palettes in `config/palette/`, wallpaper per palette, a palette from the wallpaper with matugen); `font [ui|mono <family>|list|reset]` — fonts everywhere; `look [<switch> on|off|on <switch>|daily]` — effects and desktop extras (lock, blur, shadows, dim, corners, osd, notifs, quick, pickers, search, wsicons, toolkit, wallpal, daily, compact, calendar, media, overview, updates, vault, quiet); `look compact` decides the bar's right side, which `theme` writes into the palette's `bar.jsonc` (config/waybar has no `modules-right`); `defaults [<role> <app>|list <role>]` — default apps (mimeapps.list)
- `lock` (themed swaylock-effects), `osd vol|mic|bright ...` (the media keys, level popup), `quick` (the side panel: quick settings, media, update, notifications, power; `quick status` is the bar's status button, `quick load` the cpu drawer), `notifs` (its notifications from mako, grouped by app; dismissed ids per sway session in `$XDG_RUNTIME_DIR`, because mako numbers from 1 again when it starts; eww clicks pass only ids, never app names or action keys; `notifs dnd 1h|morning` ends by itself, `notifs mute <id>` writes `~/.config/pal/mako-muted`, which the mako config includes: mako takes `include=` only before the first `[section]`, elsewhere it refuses the whole config and no notification shows), `connect wifi|bt|audio` (the panel's lists: iwd over busctl, bluetoothctl, pactl; the panel passes only the entry's number, names from the air never reach a shell), `calendar` (month + weather + khal agenda; eww's calendar counts months from 0), `rec [region|bar]` (wf-recorder, `● rec` in the bar), `restore [<file>]` (a file from the snapshots of /home, which snapper's `SYNC_ACL` lets the user read; the current file is kept as `.before-restore`), `overview` (`Super+X`, every window; keys 1-9 and Escape are the sway mode `overview`, eww windows get no keyboard), `popup sync|close` (the same for the side panel, settings and calendar: while one is open sway is in the mode `popup` (Escape, q close) or `popup-type` (settings with its find box: Escape only); every open/close of these calls `popup sync`), `vault bar` ("vlt" while `~/vlt` is open, signal 14)
- `settings` — eww window in tabs: look (palette, wallpaper, fonts), apps (defaults, optional apps), system (dnd, night, power, mode, features, update), desktop (widgets), help (docs, setup) (`Super+Shift+W`); its buttons need `:timeout` (eww kills a click after 200 ms), loops in it must not be nested or toggled visible (eww does not render them), and state that must survive `eww reload` (which `theme`/`look` trigger, and eww also does by itself when the palette scss changes) is a `defpoll` reading a file (`settings`, `settings_page`, `show_<widget>`), not a `defvar`; eww drops the backslash of `\t` in poll commands
- `docs [reference|programs|keys|commands|guide|install]` — everything as one page, built from the live files (script headers, features, apps, modes)
- `pj` jump to a project, `pj -s <plan|wip|paused|done>` set its status, `pj -l` list
- `hub check` — evaluates all hosts and shellchecks `bin/` and sway scripts
- `hub iso` / `bin/build-iso` (also on non-NixOS), `hub flash` (to USB), `hub test-install [whole|dual|replace|tui|fresh|desk]` (installer end to end in a VM, ~10 min; also tests remote unlock; `tui` drives the menus with tmux, `fresh` the freshRoot feature, `desk` the two-stage install of a workstation: `<host>-base` from the installer, the full system on first boot, `modules/first-boot.nix`; push first), `hub test-tools` (dev-hub VM + `hub selftest`), `hub test-configs` (evaluates every feature/app/disk/keyboard combination the installer can write; run it after touching modules or the installer's feature list); the installer itself is the TUI `hosts/iso/hub-install.sh` (dialog; `--yes` + flags for no questions)
- `hub vm [host]` — boot a host in a throwaway VM (ssh -p 2222 <user>@localhost, password `test`); the repo is shared at `hub.dir`. The session locks after 10 idle minutes
- New files must be `git add`ed before nix sees them (`hub switch|test|update|diff` stage `hosts/<this host>` and `users/` themselves)
