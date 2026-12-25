# Operations hub. `hub` opens a fuzzy menu of these; `hub <recipe>` runs one.
# Recipes run from the repo root, whatever directory you call them from.

host := `hostname`

[private]
default:
    @just --list

# the flake sees only files git knows: stage (not commit) this machine's
# host folder and the user files, which the installer or `hub new` may add
[private]
stage:
    @git add hosts/{{ host }} users 2>/dev/null || true

# get the newest repo. This machine's own changes (its host folder, which the
# installer and hub switch stage; flags and widgets switched here) are set
# aside, the new commits come in, and they are put back on top
[group('system')]
pull:
    git pull --rebase --autostash

# build and activate this config
[group('system')]
switch: stage
    #!/usr/bin/env bash
    # nh activates first and makes the system the boot default only after: when a single unit
    # fails to start, the new system runs but a reboot would bring back the old one. Say so.
    if nh os switch .; then bin/upd mark; exit 0; fi
    if [ "$(readlink -f /run/current-system)" != "$(readlink -f /nix/var/nix/profiles/system)" ]; then
      echo
      echo "The new system is running, but it is NOT what the next boot starts (a unit failed: see above)."
      echo "Fix it and run hub switch again, or keep it as it is with: hub boot"
    fi
    exit 1

# make what runs now the boot default (after a switch that a failed unit stopped halfway)
[group('system')]
boot:
    #!/usr/bin/env bash
    set -eu
    now=$(readlink -f /run/current-system)
    # a new generation of the system profile (the boot menu lists those), then the boot loader
    [ "$(readlink -f /nix/var/nix/profiles/system)" = "$now" ] || sudo nix-env -p /nix/var/nix/profiles/system --set "$now"
    sudo "$now/bin/switch-to-configuration" boot
    bin/upd mark

# activate until the next reboot only
[group('system')]
test: stage
    nh os test .
    @bin/upd mark

# go back to the previous generation
[group('system')]
rollback:
    sudo nixos-rebuild switch --rollback

# apply the update the weekly check prepared (branch `upd`), or update now
[group('system')]
update: stage
    #!/usr/bin/env bash
    set -eu
    # the prepared one only while it is an update of this lock: after a newer one came in (hub pull,
    # an earlier hub update) it would take the packages back
    if git rev-parse -q --verify upd >/dev/null && ! git diff --quiet HEAD upd -- flake.lock &&
      git diff --quiet HEAD upd~1 -- flake.lock; then
      git checkout upd -- flake.lock
    else
      nix flake update
    fi
    if ! nh os switch . --ask; then
      echo
      echo "Not switched. The new flake.lock is still here and the next hub switch would use it; to drop it:"
      echo "  git -C {{ justfile_directory() }} restore --staged --worktree flake.lock"
      exit 1
    fi
    : > "${XDG_STATE_HOME:-$HOME/.local/state}/hub/update"
    bin/upd mark
    # the running system is built from this lock: commit it, or it stays an edit nobody remembers
    if ! git diff --quiet HEAD -- flake.lock; then
      git commit -q -m "flake.lock: update" -- flake.lock && echo "committed flake.lock"
      git push -q origin HEAD 2>/dev/null || echo "not pushed (offline?): git push later"
    fi

# one-screen overview: mode, vpn, vault, projects, tasks, problems
[group('machine')]
status:
    @bin/status

# is this machine fully set up? lists every open one-time step
[group('machine')]
doctor *args:
    @bin/doctor {{ args }}

# guided setup: each open step of `hub doctor`, with an offer to run its fix
[group('machine')]
setup:
    @bin/doctor --fix

# this guide, every key binding and command, as one page in the browser: hub docs [tutorial|guide|keys|commands|install]
[group('desktop')]
docs page="":
    @bin/docs {{page}}

# the settings window: look, apps, features, setup steps (Super+Shift+W)
[group('desktop')]
settings *args:
    @bin/settings {{ args }}

# network: wifi, address, VPN, tailnet
[group('machine')]
net *args:
    @bin/net {{ args }}

# build this config and show which packages would change, without activating
[group('system')]
diff: stage
    #!/usr/bin/env bash
    set -eu
    new=$(nix build --no-link --print-out-paths .#nixosConfigurations.{{ host }}.config.system.build.toplevel)
    nvd diff /run/current-system "$new"

# list system generations
[group('system')]
gens:
    nixos-rebuild list-generations | head -15

# delete old generations and unused store paths (keeps the last 5)
[group('system')]
gc:
    nh clean all --keep 5

# search nixpkgs: hub search <words>
[group('system')]
search *words:
    nh search {{ words }}

# open this repo in the editor
[group('system')]
edit:
    @nvim .

# all key bindings (sway, tmux, keyboard layer, nvim, hub) in one searchable list
[group('desktop')]
keys *args:
    @bin/keys {{ args }}

# wallpaper widgets: menu, or hub widgets app|list|on|off|move|row|fields|opt|quote|edit|show|hide
[group('desktop')]
widgets *args:
    @bin/widgets {{ args }}

# effects and desktop extras on/off: hub look, or hub look <switch> on|off (blur, lock, osd, quick, ...)
[group('desktop')]
look *args:
    @bin/look {{ args }}

# is this machine behind the repo? hub upd: what is out of date; hub upd run:
# pull, then switch (the bar's "update" button). Nothing updates by itself
[group('system')]
upd *args:
    @bin/upd {{ args }}

# switch features of this host on/off: menu, or hub feature list|on|off <name>
[group('system')]
feature *args:
    @bin/feature {{ args }}

# do the tools in bin/ work here? read-only checks of every tool and the programs it needs
[group('install-and-test')]
selftest:
    @bin/selftest

# open every app window on a headless sway and fail on a crash; `data`: every page of every app, in the sandbox with a copy of your real data
[group('install-and-test')]
test-apps *args:
    @bin/test-apps {{ args }}

# the apps on a headless sway with a copy of your home, driven with clicks and keys: hub sandbox base|NAME start|shot|click|key ...
[group('install-and-test')]
sandbox *args:
    @bin/sandbox {{ args }}

# boot a host (default dev-hub) headless in a VM and run hub selftest in it (KVM)
[group('install-and-test')]
test-tools *args:
    @bin/test-tools {{ args }}

# evaluate every configuration the installer can make (each feature, all of them, dual boot, keyboards) and every host (~4 min)
[group('install-and-test')]
test-configs *args:
    @bin/test-configs {{ args }}

# install/remove optional apps (anki, spotify, gimp, ...): menu, or hub apps list|on|off <name>
[group('system')]
apps *args:
    @bin/apps {{ args }}

# homelab services from config/homelab/services: which are up
[group('machine')]
probe *args:
    @bin/probe {{ args }}

# record a call and transcribe it into ~/doc/notes/meetings (run again to stop)
[group('desktop')]
minutes:
    @bin/minutes

# change your password (also stores it for the feature freshRoot, where plain passwd is forgotten at reboot)
[group('system')]
passwd:
    #!/usr/bin/env bash
    set -eu
    passwd
    dir=/etc; [ ! -d /persist/etc ] || dir=/persist/etc
    sudo sh -c "umask 077; getent shadow $USER | cut -d: -f2 > $dir/hub-password"

# the day: what now, study sessions, the three things, the close, the hours: hub day plan|add|morning|close|time|wind ...
[group('day')]
day *args:
    @bin/day {{ args }}

# close the day (not the machine): what got done, what moves to tomorrow, the inbox, one line
[group('day')]
shutdown:
    @bin/day close

# weekly review note: time, done tasks, commits, open projects
[group('day')]
review:
    @bin/review

# empty the capture inbox line by line: task, note, delete or keep
[group('day')]
triage:
    @bin/triage

# a notification later, kept over a reboot: hub remind 25m "call back", hub remind 17:30 "leave", hub remind list
[group('desktop')]
remind *args:
    @bin/remind {{ args }}

# BIOS and device firmware updates (feature firmware)
[group('system')]
firmware:
    fwupdmgr refresh --force
    fwupdmgr update
    @# the bar's count, so it does not keep the old number until the next hourly check
    @fwupdmgr get-updates --json 2>/dev/null | jq '[.Devices[]?] | length' > "${XDG_STATE_HOME:-$HOME/.local/state}/hub/firmware" || echo 0 > "${XDG_STATE_HOME:-$HOME/.local/state}/hub/firmware"
    @pkill -RTMIN+12 waybar || true

# what is using the disk: your home, interactively
[group('machine')]
disk:
    @ncdu -x ~

# what needs attention (failed units, disk, snapshots, backups, updates)
[group('machine')]
health *args:
    @bin/health {{ args }}

# evaluate everything, lint scripts and Python, run the tests of day, bkmarker, learn and nspire
[group('system')]
check:
    nix flake check

# format nix files
[group('system')]
fmt:
    find flake.nix hosts modules home templates -name "*.nix" -exec nixfmt {} +

# boot a host's config in a throwaway VM window (password: test): hub vm [host]
[group('projects')]
vm name=host:
    @bin/vm {{ name }}

# edit encrypted secrets (creates your age key on first use)
[group('machine')]
sec:
    @bin/sec

# open, close or show the encrypted vault ~/vlt: hub vault [open|close|status]
[group('machine')]
vault action="status":
    @bin/vault {{ action }}

# run every enabled backup now
[group('machine')]
bak:
    #!/usr/bin/env bash
    units=$(systemctl list-unit-files 'restic-backups-*.service' --no-legend | awk '{print $1}')
    [ -n "$units" ] || { echo "no backup target enabled (hub.backup.* in hosts/{{ host }}/default.nix)"; exit 1; }
    for u in $units; do echo "== $u"; sudo systemctl start "$u" && echo ok || journalctl -u "$u" -n 20 --no-pager; done

# wifi stalls (connected, no traffic): hub wifiwatch [log|now]
[group('machine')]
wifiwatch *args:
    @bin/wifiwatch {{ args }}

# prove restores work: random file from snapshot and from each backup (monthly by itself)
[group('machine')]
restore-test *args:
    @bin/restore-test {{ args }}

# monitors: arrange by drag and drop, or `hub mon save <name>` / `hub mon list`
[group('machine')]
mon *args:
    @bin/mon {{ args }}

# battery, draw, time left, what costs power, advice: hub energy [saver|balanced|performance|top]
[group('machine')]
energy *args:
    @bin/energy {{args}}

# put back an older version of a file (or a deleted one) from the snapshots of /home
[group('machine')]
restore *args:
    @bin/restore {{args}}

# try `computer` (Claude uses the screen) on a headless sway
[group('system')]
test-computer:
    @bin/test-computer

# record the screen (again: stop); `hub rec region` for a part of it
[group('desktop')]
rec *args:
    @bin/rec {{args}}

# time tracked this week, by mode and project
[group('day')]
report:
    timew summary :week

# turn a PDF or scan back into LaTeX source: hub untex <file.pdf>
[group('day')]
untex file:
    @cd "{{ invocation_directory() }}" && {{ justfile_directory() }}/bin/untex "{{ file }}"

# accounting dashboard (opens the vault, starts fava)
[group('day')]
fava:
    @bin/fava-open

# your machines: pick one and SSH in (tmux resumed); hub ssh <host> [command], hub ssh add|key|info|send|get|files|wake|status|edit
[group('projects')]
ssh *args:
    @bin/hp {{ args }}

# study: today's plan, spaced-repetition cards, blurt/sheet/tutor with Claude, drills (`hub learn help`)
[group('day')]
learn *args:
    @bin/learn {{ args }}

# your link library: hub bkmarker <words> finds, add saves, app opens the window (`hub bkmarker help`)
[group('day')]
bkmarker *args:
    @bin/bkmarker {{ args }}

# your TI-Nspire CX II: files, screenshots, scripts, backup; app opens the window (`nspire --help`)
[group('day')]
nspire *args:
    @bin/nspire {{ args }}

# quotes for the watchlist; `hub mkt watch add|rm <symbol>` changes it, `hub mkt cols` the columns, `hub mkt hist <symbol>` parquet history
[group('day')]
mkt *args:
    @bin/mkt {{ args }}

# disposable lab VMs: hub lab up|down|reset <name>, hub lab list
[group('projects')]
lab *args:
    @bin/lab {{ args }}

# run a coding agent in a jailed worktree of the current repo: hub agent <name> [command]
[group('projects')]
[positional-arguments]
agent name *cmd:
    @cd "{{ invocation_directory() }}" && {{ justfile_directory() }}/bin/agent "$@"

# OpenCode in this folder with a local model: hub ai [model], hub ai up|stop|list|get|log
[group('projects')]
[positional-arguments]
ai *args:
    @cd "{{ invocation_directory() }}" && {{ justfile_directory() }}/bin/ai "$@"

# project services from devenv.nix in the current directory: hub svc up|down
[group('projects')]
svc action="up":
    @cd "{{ invocation_directory() }}" && {{ justfile_directory() }}/bin/svc {{ action }}

# build the installer USB image into iso/ (bin/build-iso, works on non-NixOS too)
[group('install-and-test')]
iso:
    @bin/build-iso

# write the installer ISO to a USB stick (only USB disks are offered)
[group('install-and-test')]
flash:
    @bin/flash

# install a test host with the real installer in a VM and boot it (~10 min, KVM); `dual`/`replace`: next to a fake Windows, `fresh`: freshRoot
[group('install-and-test')]
test-install *args:
    @bin/test-install {{ args }}

# install a host onto a machine booted from the hub ISO: hub install <host> <ip>
[group('install-and-test')]
install name ip:
    nix run github:nix-community/nixos-anywhere -- --flake .#{{ name }} root@{{ ip }}

# rebuild a remote host from here: hub deploy <host>
[group('install-and-test')]
deploy name:
    nixos-rebuild switch --flake .#{{ name }} --target-host {{ name }} --sudo

# create a project from a template in the folder you are in: hub new [template] [name]
[group('projects')]
new tpl="" name="":
    @cd "{{ invocation_directory() }}" && {{ justfile_directory() }}/bin/new "{{ tpl }}" "{{ name }}"
