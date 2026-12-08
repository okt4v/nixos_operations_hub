# cli findings (command line tools, justfile, modes, sway keys, docs, computer, tests)

## Bugs

### C1 Super+C then Escape (and Print, grab) wipes the clipboard  [P2] [S]
- Where: bin/menu `clipboard` (`cliphist list | pick clip | cliphist decode | wl-copy`); config/sway/keybindings.conf Print and Ctrl+Print (`grim -g "$(slurp)" - | swappy ... | wl-copy`); config/sway/scripts/screenshot-screen.sh; bin/grab `done_` (`wl-copy` at the end of the pipe in `text`, `qr`, `tex`)
- Evidence: REPRODUCED the cause in the sandbox: `echo keep | wl-copy; printf '' | wl-copy; wl-paste` prints an empty clipboard. CODE: no `pipefail`; when fuzzel/slurp/swappy is cancelled (Escape) or finds nothing (zbarimg: no QR code, tesseract: no text) the last stage still runs with empty input and clears the clipboard. grab also then says "Copied" with an empty body.
- Fix: in menu `clipboard`: `sel=$(cliphist list | pick clip) || exit 0; cliphist decode <<<"$sel" | wl-copy`. For Print: write the screenshot to a tmp file, only `wl-copy <file` if the file is non-empty (a small `bin/shot` script, also gives one place for the notification). In `grab` `done_`: `t=$(cat); [ -n "$t" ] || { notify-send "grab: nothing found"; exit 1; }; printf %s "$t" | wl-copy`.

### C2 "Weakest topics" in the weekly review is not sorted  [P2] [S]
- Where: bin/review line 29 (`sort -t'%' -k1,1n -s`)
- Evidence: REPRODUCED: feeding `learn topics` shaped lines (`  M ████······  70%  alpha ...`, `██········  20%  beta`, ...) gives them back in input order. The key is the text before the first `%`, which starts with a bar, so numeric sort sees 0 for every line. The note therefore lists the first five topics with a percentage, not the weakest.
- Fix: use the JSON: `learn json topics | jq -r 'to_entries[] | .key as $s | .value[] | select(.m != null) | "\(.m)\t\($s)/\(.slug)"' | sort -n | head -5` and print `- topic (m%)`.

### C3 triage: `t` on a line without a timestamp aborts, and eats two words on others  [P2] [S]
- Where: bin/triage line 17 (`cut -d' ' -f3-`)
- Evidence: REPRODUCED: inbox `- buy milk`, press `t`: `task add` fails with "Additional text must be provided" and, with `set -e`, triage dies (the rest of the inbox untouched, but triage is unusable on that line). For `- fix the bug` the task becomes "bug". cap always writes `- DATE TIME text`, but lines typed in nvim (pad note opens inbox.md) or pasted have no stamp.
- Fix: strip only a real stamp: `sed -E 's/^[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} //' <<<"$text"`; make `task add` failure non-fatal (`|| { echo failed; echo "$line" >>"$keep"; }`).

### C4 triage overwrites lines that `cap` adds while it runs  [P2] [S]
- Where: bin/triage lines 10 and 24 (reads inbox through fd 3, finally `cat "$keep" >"$inbox"`)
- Evidence: CODE: triage waits for a key per line. Super+N (cap) meanwhile appends to inbox.md; the final `cat "$keep" >"$inbox"` replaces the file with only the old lines: the new capture is lost silently. Also a crash in the middle repeats tasks already made (inbox is only rewritten at the end).
- Fix: at the end append what is new: `tail -n +$((seen+1)) "$inbox" >>"$keep"` where `seen` = line count at the start, or `flock` both cap and triage on `$inbox.lock`. Better: rewrite the inbox after every decision.

### C5 `drill` picks files the backup never contains  [P2] [S]
- Where: bin/drill line 10 (`find doc dev -type f ...`) vs modules/backup.nix excludes (`**/node_modules`, `**/.venv`, `**/.direnv`, `**/target`)
- Evidence: CODE: `dev/` projects (python .venv, rust target, node_modules) hold most of the files, so a random pick is often in an excluded path and the drill reports "FAILED (missing from the backup ...)" for a perfectly working backup. Also a file changed since the last run fails; the message admits it. A drill that cries wolf gets ignored. Files with `[ ] * ?` in the name also break restic's `--include` pattern.
- Fix: `find doc dev \( -name node_modules -o -name .venv -o -name .direnv -o -name target -o -name .cache \) -prune -o -type f -size +0 -size -5M -mmin +1500 -print` (older than the last daily run) and escape glob characters for `--include`. Optionally show which backups were skipped (USB not mounted gives a misleading FAILED).

### C6 `minutes` loses the recording when transcription fails; recordings grow big in RAM  [P2] [M]
- Where: bin/minutes lines 17-40
- Evidence: CODE: (a) the model is downloaded only AFTER the meeting; offline first use makes `curl -f` fail under `set -e`, `$run/pids` is already removed, the next `minutes` starts a new recording over `mic.wav`/`sys.wav`: the meeting is gone. Same for an ffmpeg/whisper failure. (b) `pw-record` without `--rate 16000 --channels 1` writes the default format (about 11 MB/min per file, two files) into `$XDG_RUNTIME_DIR` (tmpfs, limited to a share of RAM): a 90 min lecture is about 2 GB.
- Fix: fetch the model before recording starts; record with `--rate 16000 --channels 1` (as `dictate` does); keep the wavs (move to `~/doc/notes/meetings/.audio/<stamp>/`) until the note was written, delete after; on failure print where the audio is.

### C7 `focus` block can outlive its bar display after suspend  [P2] [S]
- Where: bin/focus line 39 (`systemd-run --user --on-active=${min}m ... focus stop`)
- Evidence: CODE: `--on-active` is a monotonic timer, which does not count time in suspend; `left()` uses wall time. Close the lid 5 minutes into a 25 minute block, open it next morning: the bar shows no focus, but sites stay blocked (/etc/hosts bind mount), dnd stays on and `timew` keeps running until the timer has counted its remaining 20 awake minutes. Not run (no systemd in sandbox); verify with suspend.
- Fix: a realtime timer: `--on-calendar="$(date -d "+$min min" '+%F %T')"`, which fires at once after resume when overdue. Also `focus stop` calls `timew stop`, which ends the tracking of the current mode/project that `mode`/`pj` started: restart it (`timew start $(cat state/mode)`) or only stop what focus started.

### C8 `net --bar` and other bar scripts have no timeouts  [P3] [S]
- Where: bin/net lines 5-8 (iwctl, mullvad, tailscale), bin/hp `--bar`/`ts_on`, bin/health
- Evidence: REPRODUCED: in the sandbox `iwctl station wlan0 show` hangs forever (no daemon/bus), so `net --bar` never returns (timeout 15 s hit). On the real machine a wedged iwd or tailscaled does the same: waybar waits for the exec, so the module (every 10 s) freezes with the old text and processes pile up.
- Fix: `timeout 2` in front of every external call in net/hp/health bar paths. Also `net --bar` builds JSON with `printf` from the SSID: an SSID with `"` or `\` makes invalid JSON; use `jq -n --arg`. `wlan0` is hardcoded.

### C9 keys cheat sheet and docs "Key bindings" show wrong descriptions  [P2] [M]
- Where: config/sway/scripts/keybinds-viewer.py (description = nearest preceding comment) fed by config/sway/keybindings.conf; used by bin/keys and bin/docs
- Evidence: REPRODUCED by running the viewer: `Super+x` is described as "Every window on one screen (look overview); lock, sleep, restart, off" (the Escape line's comment), `AudioMute` as "volume, mic, brightness; osd shows...", `Print` as the four-screenshots sentence, `Super+p` as "Hub: project jumper, quick capture, mode picker, light/dark", `Super+g` as "Grab ... and today's note", `Super+Ctrl+d` raw `exec kitty note daily`, `Super+Shift+q` the "also quick and notif" sentence; the first binding after a comment line gets the comment, the others the raw command. The `Super+r mode "resize"` line is listed inside the Resize mode section. The 20 workspace lines and the duplicated arrow/hjkl lines bury the useful ones.
- Fix: one trailing description per binding in the conf (`bindsym $mod+p exec kitty pj -j  # project jumper`) and let the viewer use only that, falling back to the command; fold `Super+1..9`, `Super+Shift+1..9` and the hjkl/arrow pairs into one row each; end a mode section at its `}`. Add `hub check` assertion: every bindsym has a `#` description.

### C10 `hp status`, `agent`: small robustness holes  [P3] [S]
- Where: bin/agent line 26 (`--ro-bind "$HOME/.config/git" ...` fails when the directory is missing, bwrap aborts), justfile `agent name *cmd` (`{{cmd}}` unquoted: `hub agent x claude -p "two words"` splits the words)
- Evidence: CODE.
- Fix: bwrap bind only `[ -d ]`; recipe: `agent name *cmd:` with a shebang recipe and `"$@"`-style (`{{cmd}}` into `set -- {{cmd}}` does not help: use `just --justfile` positional `+cmd` with `set positional-arguments` and `"$@"`).

### C11 pj: two projects with the same folder name share one tmux session  [P3] [S]
- Where: bin/pj line 79 (`name=$(basename "$dir" ...)`)
- Evidence: CODE: `dev/active/web` and `dev/work/web` (or a finished copy) both become session `web`: `pj` on the second silently attaches to the first project's session and shell directory.
- Fix: name = `<folder>-<name>` only when another project has the same basename (or always `${rel//\//-}`).

### C12 `grab`/`dictate` smaller issues  [P3] [S]
- Where: bin/dictate lines 11-27: a second press while the model downloads starts a second curl on the same `.part`; stopping gives no "transcribing…" notice (small model takes seconds to tens of seconds, looks hung); the pid file can be stale after a crash and `kill -INT` then hits a foreign pid.
- Evidence: CODE. Fix: check `kill -0` and the process name (`pw-record`) before reuse, notify "transcribing…", `flock` around the download.

## Efficiency

### C13 Bar scripts: costs  [P3] [S]
- Where: config/waybar/config.jsonc; bin/net (10 s, ~8 forks), bin/hp `--bar` (15 s; runs `tailscale status --json` twice: `ts_on` and again in `hosts`), `touchpad` module (2 s, swaymsg+jq), `rec bar` (1 s), bin/health (60 s: 2x systemctl --failed, 2 journalctl, coredumpctl, systemctl show per backup, probe with curl 4 s)
- Evidence: CODE and measured only partly (docs --build 1.6 s; probes in the sandbox are instant because nothing is installed). Not measured on the real system (forbidden).
- Fix: `hp --bar` read the JSON once; `net` use `signal` + `ip monitor`/iwd events instead of a 10 s poll, or cache (net is already told by net-trust's `ip monitor` in modules/network.nix: have it `pkill -RTMIN+N waybar`); health: move to a systemd user timer writing `~/.local/state/hub/health` that the bar reads (also gives `upd`-like cheapness); touchpad: `swaymsg -t subscribe`.

### C14 `docs` builds the whole page before checking its argument  [P3] [S]
- Where: bin/docs line 188 (the `case` is at the end)
- Evidence: CODE: `docs foo` runs pandoc (1.6 s measured here) then prints usage; `docs` always rebuilds although nothing changed.
- Fix: validate the argument first; skip the build if no input is newer than index.html (`find ... -newer`).

## UI / consistency

### C15 GUIDE/TUTORIAL gaps against the key bindings  [P3] [S]
- Where: docs/GUIDE.md line 386 (screenshots): no `Ctrl+Print` (screen -> annotate -> clipboard); no mention of `Super+m` (cursor confinement), `Super+Alt+Up/Down` (opacity), `Super+Shift+E` (exit sway), `Super+Shift+.` described as part of the side panel but it opens the notification centre (notifs); GUIDE line 1010 says `hub drill` "restores a random file from a snapshot": the snapshot part only reads and checksums it.
- Evidence: scripted comparison of every `Super+...` in the docs against keybindings.conf: no documented binding is missing in the conf (no dead bindings), all `exec` targets exist in bin/. Gaps are only the ones above.
- Fix: add the rows; correct the drill sentence.

### C16 pad usage text omits `mail`; `menu` lacks vault, remind, triage  [P3] [S]
- Where: bin/pad line 14 (`usage: pad term|note|agenda|calc|pass|music`); bin/menu `all=` list
- Evidence: CODE. The vault (`vault open|close`) is opened only via mode fin or a terminal; there is no key/menu to close it; `remind` has no launcher prompt.
- Fix: add `mail` to usage; menu sections `vault` (toggle with `vault status`) and `remind` (fuzzel prompt -> `remind $text`).

## Features

### C17 Monthly `drill` with a result in `health`  [P2] [M]
- Where: modules/backup.nix, bin/health, bin/drill
- Evidence: nothing runs drill by itself (`grep drill modules home` is empty); backups are only checked for age, never for restorability.
- Fix: a systemd timer (monthly) that runs `drill` (after C5) and writes `~/.local/state/hub/drill`; `health` reports "restore drill failed/never run for 45 days".

### C18 Merge candidates (dead / duplicate tools)  [P3] [M]
- `remind` is only a wrapper of `day remind` (9 lines): fine, keep for typing; but its usage text, `hub remind` recipe and day's own `remind` should be one place: drop the recipe (`hub day remind` exists) or keep only the wrapper.
- `focus` is NOT dead: `day session` (config/day/sessions.py lines 373, 387) runs `hub focus` for the session, so they must not merge; only fix C7 so both benefit.
- `bin/drill` (restore proof) vs `learn drill` (quant drills): same word, unrelated; rename the recipe to `hub restore-test` or `hub proof` to avoid confusion in the menu/docs.
- `card` (clipboard -> ~/doc/learn/inbox.md) vs `learn`: fine, no overlap with `learn cards`; but `card` does not escape ` :: ` already inside the clipboard text (the back may contain it and then splits wrong): use the last occurrence rule or replace ` :: ` in front/back.
- `cap`, `triage`, `note daily`, `pad note` all work on ~/doc/notes/inbox.md with different formats (`- DATE TIME text`); one tiny helper (`inbox add|list`) would remove C3/C4.

## Checked and fine
- restore: versions, put, spaces in names, `.before-restore` numbering, deleted files (sandbox with HUB_SNAP_ROOT); correct and safe.
- Bindings: no duplicate or conflicting bindsym in keybindings.conf, every exec target exists, all documented bindings exist. feature/apps list, mon list, mode errors, doctor --tsv, new py, remind list, selftest start, keys --tsv, docs --build all ran.
- config/mode/*.sh pass `shellcheck -s bash --severity=warning` (but flake `checks.scripts` does not include them: see below).
- hp, vault, feature, night, mode, fava-open, probe: no bug found worth reporting (hp separator in `ordered` is a tab, ok).
- Reminders at night: `remind 20m` across midnight fires correctly (date = calendar date).
- Test coverage gaps (for `hub check`, `hub test-apps`, `selftest`): (1) flake `checks.scripts` shellchecks `bin/*` and sway scripts only: add `config/mode/*.sh` (needs `-s bash`, they have no shebang), `config/**/*.sh`; (2) `test-apps` opens each app for 6 s with an EMPTY home, so list/empty-state paths only; run once more against a copy of the real home (`--copy-home`), grep stderr for `Gtk-CRITICAL|Traceback|Warning` not only Traceback, and click through each tab (`sandbox`-style) to catch exceptions after startup; its output dir `/tmp/hub-apps` is fixed (use mktemp); (3) selftest has no `has` for agent (bwrap), svc (devenv), drill (restic), fava-open (fava), pad (qalculate-gtk, keepassxc), fig, flash (lsblk), qr's `hyprpicker` is listed but modes' programs (zen-beta, steam, wl-mirror, virsh, uxplay) are not; no functional tests for restore/triage/cap/review/focus (restore already takes HUB_SNAP_ROOT: add a 15-line test in `hub check` like day/bkmarker have); (4) `selftest` "mode list" only lists files, it does not run `up`/`down` against a fake sway.

## Not tested
- flash, lab, test-install, test-tools, test-configs, test-computer, vm, upd-check, agent (disks, VMs, nix builds, bwrap on the real repo; read only).
- Anything needing systemd/system bus/tailscale/mullvad/iwd (focus timer C7, health costs, hp status, vault open, minutes/dictate audio, systemd-inhibit in modes meet/present: `down` kills the `systemd-inhibit` pid; whether the child `sleep infinity` keeps the inhibit lock was not verified).
- config/computer/*.py were read (client, keys, sway, computer-input, first half of hand.py), no bug found; ui.py, eyes.py, glow.py, rest of hand.py and AT-SPI paths not exercised (no a11y bus). Guard in bin/computer `on` is only `CLAUDECODE` env: `env -u CLAUDECODE computer on` bypasses it (documented as "a guard, not a wall").
