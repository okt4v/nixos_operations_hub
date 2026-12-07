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
pull:
    git pull --rebase --autostash

# build and activate this config
switch: stage
    nh os switch .
    @bin/upd mark

# activate until the next reboot only
test: stage
    nh os test .
    @bin/upd mark

# go back to the previous generation
rollback:
    sudo nixos-rebuild switch --rollback

# apply the update the weekly check prepared (branch `upd`), or update now
update: stage
    #!/usr/bin/env bash
    set -eu
    if git rev-parse -q --verify upd >/dev/null && ! git diff --quiet HEAD upd -- flake.lock; then
      git checkout upd -- flake.lock
    else
      nix flake update
    fi
    nh os switch . --ask
    : > "${XDG_STATE_HOME:-$HOME/.local/state}/hub/update"
    bin/upd mark

# one-screen overview: mode, vpn, vault, projects, tasks, problems
status:
    @bin/status

# is this machine fully set up? lists every open one-time step
doctor:
    @bin/doctor

# guided setup: each open step of `hub doctor`, with an offer to run its fix
setup:
    @bin/doctor --fix

# this guide, every key binding and command, as one page in the browser: hub docs [guide|keys|commands|install]
docs page="":
    @bin/docs {{page}}

# the settings window: look, apps, features, setup steps (Super+Shift+W)
settings:
    @bin/settings

# network: wifi, address, VPN, tailnet
net:
    @bin/net

# build this config and show which packages would change, without activating
diff: stage
    nix build .#nixosConfigurations.{{ host }}.config.system.build.toplevel -o /tmp/hub-diff
    nvd diff /run/current-system /tmp/hub-diff

# list system generations
gens:
    nixos-rebuild list-generations | head -15

# delete old generations and unused store paths (keeps the last 5)
gc:
    nh clean all --keep 5

# search nixpkgs: hub search <words>
search *words:
    nh search {{ words }}

# open this repo in the editor
edit:
    @nvim .

# all key bindings (sway, tmux, keyboard layer, nvim, hub) in one searchable list
keys:
    @bin/keys

# wallpaper widgets: menu, or hub widgets app|list|on|off|move|row|fields|opt|quote|edit|show|hide
widgets *args:
    @bin/widgets {{ args }}

# effects and desktop extras on/off: hub look, or hub look <switch> on|off (blur, lock, osd, quick, ...)
look *args:
    @bin/look {{ args }}

# is this machine behind the repo? hub upd: what is out of date; hub upd run:
# pull, then switch (the bar's "update" button). Nothing updates by itself
upd *args:
    @bin/upd {{ args }}

# switch features of this host on/off: menu, or hub feature list|on|off <name>
feature *args:
    @bin/feature {{ args }}

# do the tools in bin/ work here? read-only checks of every tool and the programs it needs
selftest:
    @bin/selftest

# boot a host (default dev-hub) headless in a VM and run hub selftest in it (KVM)
test-tools *args:
    @bin/test-tools {{ args }}

# evaluate every configuration the installer can make (each feature, all of them, dual boot, keyboards) and every host (~4 min)
test-configs *args:
    @bin/test-configs {{ args }}

# install/remove optional apps (anki, spotify, gimp, ...): menu, or hub apps list|on|off <name>
apps *args:
    @bin/apps {{ args }}

# homelab services from config/homelab/services: which are up
probe:
    @bin/probe

# record a call and transcribe it into ~/doc/notes/meetings (run again to stop)
minutes:
    @bin/minutes

# change your password (also stores it for the feature freshRoot, where plain passwd is forgotten at reboot)
passwd:
    #!/usr/bin/env bash
    set -eu
    passwd
    dir=/etc; [ ! -d /persist/etc ] || dir=/persist/etc
    sudo sh -c "umask 077; getent shadow $USER | cut -d: -f2 > $dir/hub-password"

# start the day (three things), close it, where the hours went, the wind-down: hub day morning|close|time|wind ...
day *args:
    @bin/day {{ args }}

# close the day (not the machine): what got done, what moves to tomorrow, the inbox, one line
shutdown:
    @bin/day close

# weekly review note: time, done tasks, commits, open projects
review:
    @bin/review

# empty the capture inbox line by line: task, note, delete or keep
triage:
    @bin/triage

# a notification later: hub remind 25m "call back", hub remind 17:30 "leave"
remind *args:
    @bin/remind {{ args }}

# BIOS and device firmware updates (feature firmware)
firmware:
    fwupdmgr refresh --force
    fwupdmgr update
    @# the bar's count, so it does not keep the old number until the next hourly check
    @fwupdmgr get-updates --json 2>/dev/null | jq '[.Devices[]?] | length' > "${XDG_STATE_HOME:-$HOME/.local/state}/hub/firmware" || echo 0 > "${XDG_STATE_HOME:-$HOME/.local/state}/hub/firmware"
    @pkill -RTMIN+12 waybar || true

# what is using the disk: your home, interactively
disk:
    @ncdu -x ~

# what needs attention (failed units, disk, snapshots, backups, updates)
health:
    @bin/health

# evaluate everything, lint scripts and Python, run the day and bkmarker tests
check:
    nix flake check

# format nix files
fmt:
    find flake.nix hosts modules home templates -name "*.nix" -exec nixfmt {} +

# boot a host's config in a throwaway VM window (password: test): hub vm [host]
vm name=host:
    @bin/vm {{ name }}

# edit encrypted secrets (creates your age key on first use)
sec:
    @bin/sec

# open, close or show the encrypted vault ~/vlt: hub vault [open|close|status]
vault action="status":
    @bin/vault {{ action }}

# run every enabled backup now
bak:
    #!/usr/bin/env bash
    units=$(systemctl list-unit-files 'restic-backups-*.service' --no-legend | awk '{print $1}')
    [ -n "$units" ] || { echo "no backup target enabled (hub.backup.* in hosts/{{ host }}/default.nix)"; exit 1; }
    for u in $units; do echo "== $u"; sudo systemctl start "$u" && echo ok || journalctl -u "$u" -n 20 --no-pager; done

# prove restores work: random file from snapshot and from each backup
drill:
    @bin/drill

# monitors: arrange by drag and drop, or `hub mon save <name>` / `hub mon list`
mon *args:
    @bin/mon {{ args }}

# battery, draw, time left, what costs power, advice: hub energy [saver|balanced|performance|top]
energy *args:
    @bin/energy {{args}}

# put back an older version of a file (or a deleted one) from the snapshots of /home
restore *args:
    @bin/restore {{args}}

# record the screen (again: stop); `hub rec region` for a part of it
rec *args:
    @bin/rec {{args}}

# charge to 100% this once (the 80% cap returns at the next boot)
charge:
    echo 100 | sudo tee /sys/class/power_supply/BAT0/charge_control_end_threshold

# time tracked this week, by mode and project
report:
    timew summary :week

# turn a PDF or scan back into LaTeX source: hub untex <file.pdf>
untex file:
    @cd "{{ invocation_directory() }}" && {{ justfile_directory() }}/bin/untex "{{ file }}"

# accounting dashboard (opens the vault, starts fava)
fava:
    @bin/fava-open

# your machines: pick one and SSH in (tmux resumed); hub ssh <host> [command], hub ssh add|key|info|send|get|files|wake|status|edit
ssh *args:
    @bin/hp {{ args }}

# study: today's plan, spaced-repetition cards, blurt/sheet/tutor with Claude, drills (`hub learn help`)
learn *args:
    @bin/learn {{ args }}

# your link library: hub bkmarker <words> finds, add saves, app opens the window (`hub bkmarker help`)
bkmarker *args:
    @bin/bkmarker {{ args }}

# quotes for the watchlist; `hub mkt watch add|rm <symbol>` changes it, `hub mkt cols` the columns, `hub mkt hist <symbol>` parquet history
mkt *args:
    @bin/mkt {{ args }}

# disposable lab VMs: hub lab up|down|reset <name>, hub lab list
lab *args:
    @bin/lab {{ args }}

# run a coding agent in a jailed worktree of the current repo: hub agent <name> [command]
agent name *cmd:
    @cd "{{ invocation_directory() }}" && {{ justfile_directory() }}/bin/agent "{{ name }}" {{ cmd }}

# project services from devenv.nix in the current directory: hub svc up|down
svc action="up":
    @cd "{{ invocation_directory() }}" && {{ justfile_directory() }}/bin/svc {{ action }}

# build the installer USB image into iso/ (bin/build-iso, works on non-NixOS too)
iso:
    @bin/build-iso

# write the installer ISO to a USB stick (only USB disks are offered)
flash:
    @bin/flash

# install a test host with the real installer in a VM and boot it (~10 min, KVM); `dual`/`replace`: next to a fake Windows, `fresh`: freshRoot
test-install *args:
    @bin/test-install {{ args }}

# install a host onto a machine booted from the hub ISO: hub install <host> <ip>
install name ip:
    nix run github:nix-community/nixos-anywhere -- --flake .#{{ name }} root@{{ ip }}

# rebuild a remote host from here: hub deploy <host>
deploy name:
    nixos-rebuild switch --flake .#{{ name }} --target-host {{ name }} --sudo

# create a project from a template: hub new [template] [name]
new tpl="" name="":
    @bin/new "{{ tpl }}" "{{ name }}"
