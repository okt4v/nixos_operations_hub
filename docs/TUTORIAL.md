# Tutorial

New to ophub? This is a half-hour tour. Do each step as you read it. Everything here is explained
in full in the *Guide* further down, and `/` searches this whole page.

## What ophub is

ophub (operations hub) is NixOS with a tiled desktop (Sway), set up from one folder: `~/tec/nix`.
That folder *is* your system. What is installed, how it looks and what each key does are files in it.

Two consequences:

- You do not install things by hand. You switch them on (`hub apps`, `hub feature`), then
  `hub switch` builds the system to match.
- A change that breaks something can be undone: `hub rollback`.

`Super` below means the Windows key.

## Step 1: windows and workspaces

Windows never overlap unless you ask: each new one takes a share of the screen.

1. `Super+Return` opens a terminal. Press it again for a second one.
2. `Super+h` `j` `k` `l` (or the arrows) moves between them. Add `Shift` to move the window itself.
3. `Super+f` makes one fullscreen, `Super+q` closes it.
4. `Super+2` goes to workspace 2, `Super+Shift+2` sends the window there. `Super+1` comes back.
5. `Super+x` shows every open window, numbered.

## Step 2: opening things

| Press | For |
|---|---|
| `Super+Space` | start an app by name |
| `Super+Shift+Space` | the menu: everything the system can do |
| `Super+i` | find a file, project, saved link or card |
| `Alt+Ctrl+k` | search every key binding |
| `Super+F1` | this page |

If you remember only one, remember the menu.

## Step 3: the bar and the desktop

The bar's left side shows workspaces and what is coming up. The right side has one **status button**
(network, sound, battery, notifications): click it, or press `Super+Shift+q`, for quick settings
and notifications. Click the date for a calendar. `Escape` closes these.
With more than one screen, the full bar is on the leftmost one; the others show the workspaces and the time.

On an empty workspace you see the **widgets**: your agenda, tasks and study plan on the left,
weather, month and AI use on the right, machines, markets and today's hours along the bottom.
`Super+Ctrl+w` opens the widgets app: drag them around its map of the screen, switch them off, or choose what they show.

## Step 4: make it yours

1. `Super+Shift+w` opens the settings window.
2. Under *theme* pick a palette and a wallpaper, under *fonts* the fonts. `Super+t` flips dark and light.
3. Under *apps*, tick what you want and press **Apply**.
4. Under *help*, press **fix** on any setup step that is still open (or run `hub setup`).

## Step 5: a day with it

1. **Morning.** A notification offers the day window: click *Open the morning page*. Pick what you want to get done today, as many things as you like. `Super+Ctrl+t` brings it back
   any time: *Now* says what to do, *Plan* is your week of study sessions (`plan` fills a day for you).
2. **A thought or a task.** `Super+n`, type, `Enter`. Start with `t ` to make it a task.
3. **Work.** `focus 25` holds notifications and blocks distracting sites for 25 minutes.
4. **Study.** `Super+Ctrl+l` opens today's plan and your cards.
5. **A link worth keeping.** Copy it, `Super+Shift+b`. Find it later with `Super+Ctrl+b`.
6. **Evening.** At bedtime a notification asks whether to wind down; *Wind down* warms the screen and the day window helps you close the day: what got done, what moves to tomorrow.

## Step 6: projects

```
cd ~/dev/active && hub new py hello   # ./hello with its own tools; it asks whether to make it a git repository
pj hello              # open it: editor and shell, as you left them
pj -s wip             # inside it: mark it in progress
```

`Super+p` jumps between projects. `mode` (`Super+o`) switches the whole machine to a context such
as `school`, `dev` or `game`; **none** in the same list leaves it.

## Step 7: change the system

```
hub apps on gimp      # choose
hub diff              # see what would change
hub test              # try it until the next reboot
hub switch            # keep it
hub rollback          # undo, if it went wrong
```

Files in `config/` and `bin/` work at once, without a rebuild. When the bar shows **update**,
click it: you see what is new before anything happens. Commit and push your changes, so the folder
stays the true description of your machine.

## When something goes wrong

| Problem | Try |
|---|---|
| something seems broken | `hub health`, then `hub status` |
| a switch made it worse | `hub rollback` |
| a file is gone or overwritten | `hub restore` |
| do my backups really work? | `hub restore-test` (runs by itself every month; `hub health` says when it failed) |
| the desktop looks odd after editing a config | `Super+Shift+c` reloads it |
| not sure what is still unset | `hub doctor` |

Next: **How do I…** in the Guide lists the everyday tasks, one line each.
