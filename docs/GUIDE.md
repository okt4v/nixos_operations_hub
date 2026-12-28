# ophub NixOS: user guide

How to use an ophub NixOS machine (ophub = operations hub) installed from this repo. Installing is in [INSTALL.md](INSTALL.md).

**Everything in the browser:** `Super+F1` (or `hub docs`, or the settings window's help tab) opens
one page: a **Tutorial** for newcomers ([TUTORIAL.md](TUTORIAL.md)), a reference of every program (with its usage), feature, app, default app, mode, widget,
palette, font and look switch, each with whether it is on here; every key binding and `hub` command; then this
guide and the install notes. All of it is read from the live files. Press `/` to search everything:
results show as you type, with where each one is; ↑ ↓ and Enter jump there and mark the words
(`hub docs search <words>` opens it searched). The contents on the left mark where you are; code
has a copy button. New here? Start with the [tutorial](TUTORIAL.md).

**The settings window** (`Super+Shift+W`, or `settings`; a normal window that starts floating:
move it, resize it, tile it; Escape leaves a field you typed in, then closes it, as does `Super+Shift+W` again) does most of it by click. Its pages, down
the left side: *theme* (whole themes, palette, wallpaper: *add…* takes a picture from anywhere), *effects*, *fonts*;
*bar and panel*, *widgets*; *now* (do not disturb, night light, power, mode, health, restore a file), *day* (what offers
itself, the evening), *updates*, *features*; *apps* (default apps, optional apps); *help* (the docs, the open
setup steps). `Ctrl+1`…`Ctrl+9` and `Ctrl+Page Up/Down` switch pages. The **find** box (`Ctrl+F`)
shows every row that has your words (`blur`, `browser`, `night`...), from all pages, to switch right there; `Escape` empties it.
Under each row stands what it does. An app or feature you switch waits for **Apply** (at the bottom, from then on), which runs `hub switch`.

**The bar** has the workspaces, mode, focus, cards due, drafted cards that wait, the next test (from a week before; `look exams off`) and the next calendar event on the left, and only
time and date in the middle, so the clock does not move. It keeps its right side short: one **status button** shows network, bluetooth, volume,
battery, the power profile when it is not balanced, and unread notifications as icons (point at it
for the details). cpu, memory and temperature fold behind the chip icon
(point at it; it shows the temperature or memory on its own when they run high), the tray behind
the arrow (click). The rest appears only while it matters: VPN, what is wrong (one thing in words, several as "3 problems";
point at it for the list, click it for the side panel, right click for `hub health` in a terminal), unread mail, "2 of 4 off" (your
machines on the tailnet: point at it for which, click to connect to one), "awake", what plays, and **update**. `look compact off` brings back the full row.
With several screens the whole bar is on the leftmost one (arrange them with `hub mon`); the others
get a small bar with the workspaces, the time, a recording and `● claude` (`bars` says which screen
has it; `look onebar off`: the whole bar everywhere, which costs the bar's scripts once per screen).

**The side panel** (click the status button, or `Super+Shift+Q`): the time and the battery (with the measured time left; a click opens `energy`) at the
top (the cog opens all settings), then what **needs attention**, if anything (from `hub health`; *look* runs the command that shows
more), then quick settings as tiles (wifi and bluetooth with the network
or the number of devices, do not disturb, night light; small ones for the microphone, stay awake (no
lock, no dark screen when idle), the touchpad while typing, quiet for an hour or until 7:00; below them a screenshot, the text in an area, a colour from the screen, a recording), sliders
for volume (its icon mutes; its `▸` lists the outputs and each app that plays, with its own volume), the
microphone, brightness and the night light's warmth, the power profile, what plays
(play/pause, next), the
next event today, "update" with the new commits when the machine is behind the repo, the
**notifications** grouped by app (each with its own buttons, such as Open or Reply, while it is
still on screen; `×` dismisses one, *clear* an app's, *mute* hides that app's from now on, *later* holds that app back for the digest, *clear
all* every one), and at the bottom lock, sleep, log out, restart, off (hover for the name; the last three ask *sure?*: a second click within 5 seconds does it).
Brightness goes on a curve, as the eye sees it: the keys step by 5 and by 1 at the dim end, so the
screen never goes black; volume steps to the next multiple of 5. The `▸` next to wifi, bluetooth and volume
opens a list: networks (a click connects; a new one with a password asks in a terminal; the
connected one disconnects), paired devices with their battery, sound outputs (a click moves what
plays there) (`connect`). An open list follows devices that connect or leave by themselves. The laptop only sends
sound over bluetooth: a phone cannot play through it. The list's `↻` looks again: a fresh wifi scan, or 8 seconds of bluetooth
discovery, after which new devices nearby are listed too ("new: click to pair": a click pairs, trusts
and connects one in pairing mode; one that wants a PIN pairs in `bluetoothctl`). *quiet 1 h* and *quiet until 7:00* are do not disturb that ends by itself.
Muted apps are listed in the settings window (*bar and panel*), where a click unmutes one. **The digest:** an app held with *later* pops up no more; what it sends waits in the panel, and at 12:00, 17:00 and 20:00 one notification says who wrote ("Thunderbird 3: Theo, Anna"). `notifs digest at 09:30 18:00` sets the times, `notifs digest now` sums up at once, *held* in the panel lets the app through again. Right click on the status button opens the settings window.
Popups open on the screen you are working on. A click on the **date** opens a month with
the day's agenda, what begins in the next seven days, and the weather; click a day for its agenda, *today* to come back. **`Super+X`** shows every window, numbered, with workspace and a
picture: click one or press its number; `Escape` closes.

`Super` is the Windows key. Every key binding on the machine is searchable with `Alt+Ctrl+K`
(or `hub keys`); that list is read from the live config, so it is the reference. This guide
only names the bindings you need daily.

## The three commands to remember

| Command | What it does |
|---|---|
| `hub` | Fuzzy menu of every operation, with a preview of what each one runs. `hub <recipe>` runs one directly; `h` and `ophub` are aliases. `hub --list` shows them grouped. |
| `seek` | One search over documents and notes, projects, saved links (matched by category and tags too) and cards (`Super+I`, or *search* in the menu). |
| `pj` | Jump to a project (`Super+P`: if it is open in a window already, you go there). |
| `mode` | Switch context (`Super+O`). |

And for what is installed:

| Command | What it does |
|---|---|
| `hub feature` | Switch features on and off. |
| `hub apps` | Install or remove optional apps (Anki, Spotify, GIMP, Signal, ...). |

**Setting up** a new machine: `hub setup` goes through every open one-time step and offers to run its
fix; the settings window (`Super+Shift+W`) shows the same steps with a **fix** button each.

If something looks wrong: `hub status` (overview, with the age of the newest snapshot and of each backup), `hub health` (problems), `hub doctor`
(one-time setup steps still open, plus: disk space, unpushed repo changes, programs in
`~/.local/bin` that hide the Nix ones). `hub selftest` checks that every tool in `bin/` runs and
finds the programs it needs (read-only; also good in `hub vm` after a change).

## How do I…

The everyday things, each with the quickest way. In the docs page (`Super+F1`), `/` searches all of it.

| I want to… | How |
|---|---|
| make it louder than 100 % | keep pressing volume up (or drag the side panel's slider): it goes on to 150 %, PipeWire's software gain above what the speakers do at 100 %; very loud sound can distort up there |
| see what a command takes | type it and press Tab: subcommands with what they do, then names (`hub feature on <Tab>`, `look blur <Tab>`, `theme <Tab>`). The header of `bin/<command>` is the full help |
| add a symbol to the markets watchlist | `hub mkt watch add AAPL` (checked with Yahoo first); `hub mkt watch rm AAPL`, `hub mkt watch` lists it, `hub mkt watch edit` opens `config/market/watchlist`. Symbols as on finance.yahoo.com: `VWCE.DE`, `BTC-EUR`, `EURUSD=X`, `^GSPC` |
| choose what the markets widget shows | the widgets app (`Super+Ctrl+W`), *markets*: 1d 1w 1m 3m 6m ytd 1y, day range, 52-week position, sparkline; or `hub mkt cols` |
| start a project | `hub new <template> <name>` (templates: c dsa go ndless node pen py quant rust tex typst; `hub new` alone asks) creates `<name>` in the folder you are in, with its devshell, and asks whether it gets git. In `~/dev/active` it is a project `pj` knows. Then, inside it, `pj -s wip`: the *projects* widget shows wip, plan and paused projects |
| write a paper or a school document | `hub new typst <name>`, then the kind: *paper* (title page, contents, citations from `refs.bib`), *protokoll* (a lab report: question, hypothesis, materials, steps, a table of measurements, evaluation, error analysis), *handout* (one page in two columns for a presentation) or *aba* (the abschließende Arbeit: cover page, abstract, contents, figures, sources, the declaration). Your name and school come from WebUntis, the class from `class = 7A` in `~/doc/learn/learn.conf`. In nvim `\ll` compiles it continuously and opens the PDF in zathura, which redraws as you type (`\lv` shows it again, `\le` the errors), as `\ll` does for LaTeX; nvim checks and formats it (tinymist). LaTeX: `hub new tex` |
| check grammar in an essay | in nvim, Markdown, Typst and LaTeX are checked on every save (LanguageTool, on this machine): grammar, commas, style, German by default. `<leader>ca` on a mark: fix it, add the word to your dictionary, or switch that rule off (kept for good). `<leader>ul` switches German, English, French; a file can set its own (`<!-- LTeX: language=en-GB -->`) |
| write Typst faster | snippets in nvim, typed then Tab: `frac`, `mi`/`mb` (maths), `ali` (aligned equations), `ce` (a chemical reaction), `eq` (equilibrium), `un` (a number with its unit), `mtab` (table of measurements), `csvt` (a table from a CSV), `fig` (figure with source), `cite`, `fn`, `steps`, `cols`, `box`, `int`, `der`, `lim`, `sum`, `vec`, `pb` (`config/nvim/snippets/typst.json`) |
| read a Markdown file | `mdview notes.md`: a bare window with zathura's keys. `j`/`k`, `d`/`u` half a page, `Space`, `gg`/`G`; `/` search, `n`/`N`; `Tab` the headings (`j`/`k`, Enter); `+`/`-`/`=` zoom; `Ctrl+O` or Backspace back after a link; `r` read again, `q` close |
| see a Markdown note as I write it | in nvim `\ll` opens it in `mdview`, drawn again on every save; `\lv` goes to the cursor's line there. `\lx` writes a PDF beside the note (pandoc through Typst, no LaTeX); `<leader>mp` a browser preview that scrolls along |
| click something without the mouse | `Super+;`: a label on every button and link, type it and it is clicked. `Super+Shift+;` points anywhere: pick a tile, narrow it down, `Enter` moves the pointer there, `g`/`h`/`b` clicks left/right/middle; Backspace goes a step back, Escape stops |
| see a clearer diff | `git dft` (also `git dlog`, `git dshow`): difftastic compares by syntax, so a reformat or a moved block is not a wall of red and green. In lazygit, `\|` switches between delta and difftastic |
| jump into a project | `Super+P` (`pj`): its tmux session with nvim, as you left it |
| add a task | Every task has a deadline: its last word. `Super+N`, then `t buy milk friday` (also `morgen`, `20.12.`, `2026-12-20`, `bis 20.12.`; without a day it asks); the same line in the day window, or `day add t buy milk friday`; or `task add buy milk due:friday project:home` (taskwarrior refuses one without `due:`, and taking a deadline off). A task is for today only when you pick it as one of today's things. Move a deadline: `task <id> modify due:monday`. Done: `task <id> done`. The *tasks* widget shows the most urgent, due ones in red/amber |
| note a thought for later | `Super+N` and type it: it lands in `~/doc/notes/inbox.md` (the *inbox* widget); `hub triage` sorts it later |
| focus for a while | `focus 25 math` (25 minutes, subject math; `focus` alone: 25 minutes): notifications held, distracting sites blocked, time logged. `focus stop` ends it. The *focus* widget shows it and today's tracked time |
| see what to do now | `Super+Ctrl+T` (`day`): the lesson, the session or how long you are free, today by the hour, and the other apps |
| put a study session in | `Super+Ctrl+T` › *Plan*, `+` on a day; or type `mathe 16:00 45` into the line on *Now* (`day add mathe fri 16:00 45 weekly`) |
| have my study time planned | *Plan* › `plan` under a day, or *plan my day* on *Now*: untick what you do not want, *Add them* |
| be reminded of something | `remind 20m tea`, `remind fri 17:30 leave`, `remind 07:00 daily vitamins`; `remind list`, `remind rm <n>` |
| keep a habit | type `habit read` on *Now*, tick it each day; *Week* shows the streaks |
| take back a change to my plan | `Ctrl+Z` in the day window, or `day undo`: the last session, reminder, habit or plan you added, moved, skipped or deleted, for 15 minutes |
| start the day | a notification offers it at the first use of a day; or `Super+Ctrl+T` › *Morning*, `day morning`. Pick today's things (no limit): they are at the top of the *tasks* widget |
| close the day | it opens when you choose *Wind down*; `hub shutdown` or `day close`: done, tomorrow (its deadline moves to tomorrow) or later (a week from now), the inbox (a line made a task is due by the day at its end, else in a week), one line into today's note |
| get mail and chats in batches, not one by one | the side panel, the app's *later*: its notifications wait there, and one summary comes at 12:00, 17:00 and 20:00 (`notifs digest at …`) |
| see whether my battery is wearing out | `energy health`: capacity month by month and the points lost since the first (it starts counting once the feature `power` runs) |
| see where my hours went | `Super+Ctrl+T` › *Time*, `day time`, `day time week`, the *time* widget. Something counted wrong: `day now`, then a line in `config/day/rules` |
| go to bed earlier | `day wind at 22:30 23:30` (the second: before a day without school), or the settings window, *day*: then it asks. Wind down any time: `day wind now`; end it: `day wind stop` |
| add a calendar event | in your calendar app (phone, Thunderbird): with the feature `calendar`, iCloud calendars sync here (`vdirsyncer sync`); or `khal new 2026-12-10 14:00 15:00 Dentist`. The *agenda* widget and the bar show what is next |
| sit a timed practice test | `mode exam 90` (minutes; `mode exam` alone: 50): notifications held, the screen does not sleep, the bar counts down, a note 5 minutes before and at the end, then the mode ends by itself. `mode -` stops early. Nothing is blocked |
| switch to a mode (work, school, game…) | `Super+O`, or the settings window, *now* (each mode's tooltip says what it does) |
| leave a mode (be in none) | `Super+O` → *none*, the *none* button in the settings window, or `mode -` |
| arrange the wallpaper widgets | the widgets app (`Super+Ctrl+W`): drag them on its map of the screen, or down to *switched off*; a click shows what each shows; it says when a side of the screen gets too full (`widgets check`) |
| change the quote on the wallpaper | click it (or `widgets quote`). How often it changes by itself: the widgets app, *quote*, or `widgets opt quote every 60` (minutes; 0 = only on a click). Your own quotes: a line in `config/quotes/quotes` |
| connect to one of my machines | `Super+Ctrl+S` or `hub ssh`; add one with `hub ssh add <name> <user@address>` |
| watch a homelab service | a line `name url` in `config/homelab/services`: the *services* widget and the bar's health show when it is down |
| change the weather location | `weather` in your user file (`users/<login>.nix`), then `hub switch` |
| turn the widgets off for one theme | hub Themes (`Super+Shift+T`), *edit*, widgets *off*; or `theme set <theme> widgets off` |
| change colours, wallpaper, fonts | `Super+Shift+T` (hub Themes: all of it in one click), `Super+T` (dark/light), the settings window, *theme* and *fonts* |
| go back to how it looked before a theme | hub Themes (`Super+Shift+T`), *↶ back*; or `theme back` |
| keep how it looks now before trying others | hub Themes, *+ new theme*; or `theme save <name>` |
| make the terminal see-through | `look term 88` (percent; 100 = solid), the slider in hub Themes, the settings window's *effects* |
| install or remove an app | the settings window, *apps*, then Apply; or `hub apps on <name>` and `hub switch` |
| find anything by name | `Super+I`: files in `~/doc`, projects, saved links, cards. Names only; its first entry, *search the text of files*, looks inside the text files and PDFs of `~/doc` |
| see where your time went | `day screen [today\|week\|month]`, or the *Time* page of `Super+Ctrl+T`: apps, programs in terminals (nvim, claude), websites, what played (also in the background), how long things ran |
| find a key binding | `Alt+Ctrl+K` (searchable), or this page's key bindings |
| save a link | copy it, `Super+Shift+B` (a notification says so). Or `Ctrl+V` in the bkmarker window, or `bkmarker add <url>` |
| find a page I saved | `Super+Ctrl+B` and type what it was about; `bkmarker <words>` in a terminal; *bookmarks* in the menu (`Super+Shift+Space`) opens one straight away. See *Bookmarks* |
| find a word in a school book | *Books*, ☰ › *Find*: the hits are marked on the page (the first search of a book reads its pages once, about 15 s); or `learn book find <book> <words>` |
| bring in my browser's bookmarks | the bkmarker window, *Add* (`Ctrl+7`): the browser's name; or `bkmarker import zen` |
| move files to or from my calculator | plug it in, *hub Nspire* in the launcher, *Files*; or `nspire put a.tns`, `nspire get /a.tns`. See *Calculator* |
| write a program in C++ or C for my calculator | `hub new ndless <name>`, then in it `make emu` (tries it in the emulator) or `make send` (the real one). See *Calculator*, *Ndless* |
| put a program from the internet on my calculator | unzip it, then its `.tns` files with *hub Nspire* › *Files*. See *Calculator*, *Ndless* |
| put a Python script on my calculator | *hub Nspire* › *Scripts*; or `nspire make a.py --send` |
| study today | `Super+Ctrl+L` (the learn window) or `learn`: today's plan; `learn go` starts the next block. See *Learning* |
| use my phone as touchpad or keyboard, send files to it | the KDE Connect app, paired once, both on the same wifi; from here `kdeconnect-cli -n <phone> --share <file>` or the tray icon |
| review my cards | `learn review`, the *Review* tab, or click `cards N` in the bar. The phone page: `learn deploy <user@server>` |
| make cards | *Cards* › `+ card`, or write `front :: back` lines into a topic file (`learn edit mathe/integralrechnung`); from a PDF or a photo of notes: `learn cards <file> <subject>/<topic>`; from the clipboard: `Super+Ctrl+F` |
| translate something | select it, `Super+Shift+Y`: a free model translates it into German (German into English), the notification has *Copy*. Another language: `learn tr französisch` (the selection, else the clipboard) |
| copy text out of a picture, video or scan | `Alt+Print`, select the area: its text is in the clipboard (`shot text`); *Make cards* in the notification drafts cards from it |
| make cards from something I am reading | select the text (a PDF, a school book, a web page), `Super+Shift+G`, pick the subject: a free model drafts cards from it, and a notification takes you to check them (`learn grab [subject]`; nothing is kept before you check) |
| check what I remember | `learn blurt <subject>/<topic>`: write everything down, Claude finds the gaps (or the *Write* page) |
| check that my backups really restore | `hub restore-test` (it also runs every month; `hub health` says when it failed or has not run for 45 days) |
| get a practice sheet | `learn sheet <subject>/<topic>`, then `learn sheet check <subject>/<topic> <photo of your solutions>` |
| be quizzed | `learn tutor <subject>/<topic>` (Socratic, in German for school subjects); `learn drill prob` for quant interview questions |
| put a test into the plan | a calendar event like "Mathe SA" with the topics in its description; the plan gives it more blocks as it comes closer |
| get my essay marked | `learn essay deutsch text.md --task="Kommentar, 400 Wörter"`, or the *Write* page, mode *essay* |
| write a mock Matura | *Practice* › Mock Matura, or `learn exam mathe` (PDF, timed), then `learn exam check mathe foto1.jpg foto2.jpg` |
| make image cards (biology, maps) | `learn occlude zelle.png biologie/zellbiologie`: draw boxes over the labels (or *Cards* › `image cards…`) |
| practise for trading interviews | the *Practice* page, or in the terminal `learn drill math 80in8`, `learn drill mm` (market making), `learn drill prob`; `learn move` explains today's market |
| practise coding problems | *Practice* › Blind 75, or `learn dsa` (the Blind 75), `hub new dsa practice`, then `solve new two-sum` and `solve test two-sum` |
| see what to change in how I study | *Stats* › Report, or `learn coach` (Sundays it reminds you) |
| get ready for a Schularbeit | *Planner* › `+ test`, *choose* its topics; Today's plan then has each day's step |
| get cards from a school book | *Books* › Claude's panel › ⋯ › *Cards from this page or chapter*: Claude drafts them and finds the topic, you keep the good ones |
| set a goal | *Planner* › Goals |
| practise an oral Matura exam | the learn window › *Matura* (`Ctrl+M`) › *Oral exam*: draw two topics, take one, prepare against the clock, speak |
| plan which subjects to take for the Matura | the learn window › *Matura* (`Ctrl+M`) › *Choose*; `learn matura` shows your plan and the dates. See *Matura and ABA* |
| work on my ABA | the learn window › *ABA* (`Ctrl+L`); `learn aba` says what is next |
| read a paper for my ABA and keep quotes with their page | *ABA* › *Read*: drag over the text, *quote for LaTeX* |
| look into a data file (CSV, Excel, a zip of CSVs) | *ABA* › *Data*; the file has to be in the folder of your paper |
| note a meeting about my ABA, or that I used AI | *ABA* › *Protocol*, or `learn aba log "Gliederung besprochen" meeting`, `learn aba ai "sources on CACs" ChatGPT` |
| enter my school marks | the *Grades* page, or `learn marks add mathe 2 "SA 1" 2` (1-5, what, how much it counts); `learn marks need mathe 2` says what the next one needs |
| look at a page of my school book with Claude | *Books*, the page (or two), C, write the question, *Ask* (tick *mark it on the page* to have it marked); A selects one part to ask about; `learn book ask mathematik 43 "Hinweis zu 2.91"` |
| draw in my book | *Books*, *Edit* (Ctrl+E): pen, highlighter, box, text, note; it shows in digi4school too |
| code with an AI that runs on this machine | `hub ai` in the project's folder; `hub ai stop` afterwards |
| ask any AI about school | just ask Claude Code or OpenCode: they read `learn brief` (tests, lessons, homework), and enter a lesson you tell them about |
| see how much AI I have used, and my limits | `aiuse`, or the *AI* widget on the wallpaper (`widgets on ai`) |
| use free AI where it is good enough | see *Which AI answers* under *Learning* |
| put today's lesson in | *Today* › `+ lesson` (keywords or photos of the board), `learn lesson mathe "Kettenregel"` or `learn lesson mathe foto.jpg`: notes and cards in the right topic, reviewed today |
| tell it what class is doing | `learn class mathe/integralrechnung` (or the *not yet* / *in class* / *taught ✓* button of each topic on *Topics*): the plan follows school |
| get cards for a topic I have nothing on | `learn seed mathe/integralrechnung` (starter cards from the curriculum), or *seed* on the topic |
| learn the words in a text | `learn vocab französisch text.pdf` (a photo works), or *Topics* › `vocab from…` |
| go over everything before a test | `learn cram mathe/integralrechnung`: every card once, due or not |
| get my timetable and homework from WebUntis | the learn window › *Planner* › *Timetable*: find your school, sign in once (or `learn untis login`). See *WebUntis* |
| get ready for a Schularbeit with my own material | *Planner* › the test › *prepare ›*: tell Claude in the chat what comes (or Ctrl+V a photo or screenshot of the Stoff), or click *Such das Material* and it looks itself; what it chooses shows up beside the chat, then *make cards + practice test*, and let it quiz you there; or `learn prepare chat englisch` in the terminal |
| make the topic lists follow my class | *Topics* › a subject › ⋯ › *follow my lessons*; all of them: `learn follow all` |
| find time for homework | new homework from WebUntis or eduvidual comes as a notification with *Plan it*: a 30-minute session in the first free time before it is due (after school, around your calendar and sessions). Any time: `day fit mathe 2027-01-14 45 Referat` |
| see my homework | the learn window › *Homework* (`Ctrl+H`), or `learn homework`: WebUntis, eduvidual and your own in one list |
| put in homework that was only said in class | *Homework* › `+ homework` (subject, what, for when), or `learn homework add fri mathe S. 45, 3a`; `learn homework rm <n>` takes your own away again |
| get my courses and assignments from eduvidual | the learn window › *eduvidual* (`Ctrl+U`) › *sign in in the browser* (or `learn edu login`). See *eduvidual* |
| make cards from a file on eduvidual | the learn window › *eduvidual* › the file's `cards`; `ask` talks about it with the tutor |
| am I ready for a test? | the bar's test shows a percentage: how much of its cards you would remember on the day without more study (red under 85%); its tooltip, `learn tests` and the test's page say how many of the weakest cards get you there (`learn cram <subject>`). The *tests* widget shows it too |
| note what we did in class | half an hour after your last lesson a notification asks, with a button per lesson (the ones the teacher described in WebUntis first): it opens `learn lesson` with that entry, you add your keywords, Claude makes notes and cards in the right topic. Any time: `learn lesson mathe` |
| see tomorrow's lessons or my homework | *Today* in the learn window, `learn untis`, `learn untis week 1`, `learn homework`; on the wallpaper: `widgets fields study due plan lessons homework` |
| put a Schularbeit in the calendar | *Today* › `+ test`, or `learn test add 2027-01-14 mathe "Integrale, Ableitungen"` (a day can also be typed as `14.1.`, `fri` or `morgen`; `learn tests` lists them; the same one twice is refused). Changed or cancelled: *Planner* › the test › ⋯ (name, day, subject, note; remove), or `learn test edit "2027-01-14\|Mathe SA" --date=2027-01-21 --title=… --note=… --subject=…`, `learn test rm "2027-01-14\|Mathe SA"`. A test of your calendar is changed in the calendar; one of WebUntis only in learn (WebUntis keeps its own), and removing it hides it: *show again* under the tests, or `learn test show all` |
| set a card aside | *suspend* in review or on the *Cards* page (`learn suspend <id>`) |
| pick which AI answers | the *Claude model* list in the window's sidebar (also on Books): Fable, Opus, Sonnet, Haiku (always that one) or Auto (free models for easy tasks), for every AI tool in the window; in the terminal `model = …` in `learn conf`, or `LEARN_MODEL=haiku learn …` |
| change the topic lists or my daily goal | `learn edit <subject>` (its `topics.md`, `[matura]` marks the Matura pool); `learn conf` (goal, block length, new cards a day, the review cap, Matura date, the folder of your ABA) |

**What feeds each widget:**

| Widget | Its data comes from |
|---|---|
| agenda | your calendars (`khal`; feature `calendar` syncs iCloud) |
| tasks | taskwarrior (`Super+N` with `t <what> <day>`, `task add ... due:`) |
| focus | `focus`, the current mode, time tracked by timewarrior |
| projects | `pj` statuses (`pj -s wip` inside a project) |
| system | this machine; problems from `hub health`; machines down from `hub ssh` |
| net | wifi, address, VPN, tailnet (`net`) |
| markets | `config/market/watchlist` (`hub mkt watch`) |
| weather | the location in your user file |
| music | whatever plays (Spotify, a browser…) |
| inbox | the last lines of `~/doc/notes/inbox.md` (`Super+N`) |
| month | the date |
| services | `config/homelab/services` |
| hosts | your machines (`hub ssh`) |
| study | `learn`: cards due, streak, today's plan, tests from the calendar and WebUntis, lessons and homework (WebUntis, eduvidual) |
| quote | `config/quotes/quotes`: one per line, `the words \| who said it` |
| time | `day watch`, counted by `config/day/rules` |
| welcome | the open setup steps (`hub doctor`) |

## Changing the system

The repo lives at `~/tec/nix`.

- **A switch that stops halfway:** when one service fails to start, `hub switch` says so: the new
  system runs, but the next boot would start the old one. Fix it and switch again, or keep what runs
  with `hub boot`.
- **Updates of the repo:** `hub pull`, then `hub switch`. A plain `git pull` refuses ("changes to be
  committed"): the machine's own folder `hosts/<this machine>` is staged on purpose (Nix only sees
  files git knows), and switching features, apps or widgets edits files too. `hub pull` sets those
  aside, pulls, and puts them back.
- **Dotfiles** in `config/` and **scripts** in `bin/` are linked live. Edit, reload the program
  (`Super+Shift+C` for sway), done. No rebuild. Exception: `config/kanata` needs `hub switch`.
- **Everything else** (`modules/`, `home/`, `hosts/`): edit, then `hub switch`.
  `hub test` activates until the next reboot only; `hub rollback` returns to the previous generation.
- `hub diff` shows which packages a switch would change. `hub check` evaluates all hosts, lints the scripts and Python and runs the `day`, `bkmarker`, `learn` and `nspire` tests. `hub test-apps` opens every app window on a hidden screen and fails on a crash; `hub test-apps data` does it for every page of every app in `hub sandbox` (a headless sway with a copy of your real home and this repo, never your logins, driven with clicks and keys: `hub sandbox base` once, then `hub sandbox <name> start|shot|click|key|type|stop`; its header says more) and also fails on a Gtk warning. `bin/check-tools` (part of `hub check`) tests triage, cap, review, restore, restore-test, focus and the clipboard guards with invented data, and fails when a key binding in `config/sway/keybindings.conf` has no description: the comment line directly above it is the description that `keys` and the docs show. `hub health` also names programs that crashed three times in a week; `health seen` forgets the ones so far; it says "all well" when there is nothing. Boot does not wait for the network. Docker starts at the first `docker` command, not at boot. Ports 8000 and 8080 (dev servers, for your phone) are closed on wifi that is not in `hub.net.trusted`. Mullvad is on only while you turn it on (`vpn`) or in `mode travel`, which forces it with lockdown; leaving `travel` turns it off. Tailscale works beside it: tailnet addresses and Tailscale's DNS go around the VPN (`modules/network.nix`).
- **Tests** (local, need KVM): `hub test-install [whole|dual|replace|tui|fresh|desk]` installs with the real
  installer in a VM (`tui` through its menus by keystroke; `desk` a full desktop in two stages, base then first boot); `whole` also hibernates and resumes the installed system; `hub test-tools` runs `hub selftest`
  inside a dev-hub VM (a failure is named again in the summary); `hub test-configs` evaluates every configuration the installer can write.
- **Disk space**: when a build leaves less than 5 GB free, Nix deletes unused store paths until 20 GB
  are free (your generations stay). Old generations are pruned on their own (the newest 10, and
  all from the last 14 days, stay).
- New files must be `git add`ed before nix sees them.
- **You** are a file: `users/<login>.nix` holds everything personal (login, full name, email, git
  identity, SSH keys, mail and calendar servers, weather location; every field is listed in
  `modules/user.nix`). A host names its user with `hub.user = import ../../users/<login>.nix;`.
  Someone else on this repo: copy your file to `users/<their login>.nix`, change it, point their host
  at it (the installer does this for a new host). Change a value, then `hub switch`.
- **Updates: nothing updates by itself.** Every hour the machine asks the repo whether it has new
  commits (`upd fetch`). When it is behind, or the running system was built from an older commit
  than the checkout (and the change needs a rebuild), the bar shows **update**, or **switch** when
  the repo has nothing new and only your own commits are not applied yet (`hub switch` clears it;
  a switch remembers the files it was built from, so committing them afterwards does not count);
  the side panel and the settings window list the new commits. Click it (or *update now* in the side panel or the
  settings window, *updates*): a terminal shows what is new (`upd log`), Enter pulls the repo
  (`hub pull`) and switches (`hub switch`); it asks for your password there. `upd` says what is out of
  date; the switch `updates` turns the check off.
- **Package updates:** a weekly timer builds the newest packages on the branch `upd` and notifies
  you; `upd log` (the update terminal too) lists them with old and new versions; `hub update` (or
  *install package updates* in the settings window) installs them and commits and pushes the new
  `flake.lock`, so the repo says what runs; say no and it tells you how to drop the new lock again. Firmware
  updates show there too (feature `firmware`).
- `hub gc` deletes old generations (keeps 5). `hub search <words>` searches nixpkgs. `, <program>` runs a program once without installing it.
- `hub vm [host]` boots a host's config in a throwaway VM window (password `test`). `Super+Shift+Escape` gives your shortcuts back to the host.

## Apps

Apps you may or may not want are a list in `hosts/<host>/apps.nix`, one per line, `true` =
installed. The same controls as features:

- `hub apps` opens a menu (also in the desktop menu, `Super+Shift+Space` → apps): Tab marks,
  Enter toggles, then it offers `hub switch`, which installs or removes them.
- Or click them in the settings window (`Super+Shift+W`, page *apps*), then **Apply**: that runs
  `hub switch` in a terminal.
- `hub apps list`, `hub apps on|off <name>`.

The catalog: firefox, chromium, thunderbird, spotify, mullvad (window), obsidian, anki, zotero, onlyoffice,
libreoffice, vscode, opencode, gimp, inkscape, krita, darktable, audacity, kdenlive, qalculate, openscreen,
godot, aseprite, blender, freecad, vlc, calibre, signal, element, telegram, discord. Always there:
the browser, KeePassXC, mpv, LocalSend. A new app is a line in `home/apps.nix` (which package) and
one in each host's `apps.nix`; a name there that the catalog does not know stops the build with
its name. New hosts from the installer start with none and pick in a checklist.

**Default apps** (which app opens links, PDFs, images, video, audio, text, folders and mail):
the settings window, page *apps*, or `defaults` (all roles), `defaults list browser`, `defaults
browser firefox`. It writes `~/.config/mimeapps.list`, no rebuild; links, `xdg-open` and `$BROWSER`
follow it. A new machine starts with Zen, zathura, imv, mpv and Nautilus. Firefox and Chromium
are apps above (`hub apps on firefox`, then `hub switch`); with the feature `browser` Firefox gets
the same extensions and privacy settings as Zen.

## Features

Switch them with `hub feature`, or click them in the settings window (`Super+Shift+W`, tab
*features*), then **Apply** (`hub switch`).

Everything optional is a flag in `hosts/<host>/features.nix`, one per line.

- `hub feature` opens a menu: Tab marks, Enter toggles, then it offers to run `hub switch`.
- `hub feature list` shows every feature, its state and what it is.
- `hub feature on|off <name>` sets one; apply with `hub switch`.

| Feature | What you get |
|---|---|
| `keyboard` | Caps = Esc/Ctrl and the Space layer |
| `dev` | Docker, direnv, compilers, editor tooling |
| `lab`, `hack` | Lab VMs; the `hack` boot profile |
| `play` | Steam and games |
| `meetings`, `minutes` | Noise-suppressed mic and OBS; call recording with transcript |
| `snapshots`, `power` | `/home` snapshots; power profiles, measured battery estimates (`hub energy`) |
| `hibernate` | A swapfile: suspend becomes hibernate after 2 hours, a critical battery hibernates; `menu power` gains `hibernate` |
| `firmware` | `hub firmware`: BIOS and device firmware updates |
| `oom` | A runaway process is stopped before the machine freezes |
| `wifiwatch` | `wifiwatch` logs when wifi says connected but no traffic gets through (the router, internet, DNS and the driver's messages at that moment); `wifiwatch` alone counts the stalls of the last week, `wifiwatch now` checks the link right now |
| `batteryAlert` | Notifications for low and critical battery (the charger plugged in or out, charging and full show nowhere) |
| `nightlight` | Warmer screen: the side panel's button (or `Super+Shift+N`) switches it, `night auto` follows the sun until you log out. Off after every boot (the wind-down still turns it on at its time) |
| `splash` | Graphical boot (firmware logo, spinner with the ophub logo under it, the passphrase asked there) instead of kernel messages; the login screen in the palette's colours. Old hosts get the line (off) the first time `hub feature` runs |
| `timezone` | The clock follows your location |
| `boxes` | distrobox: other Linux distributions as containers sharing your home |
| `phone` | KDE Connect: clipboard, files, the phone as touchpad and keyboard, find my laptop |
| `mail`, `calendar` | Terminal mail; calendar sync (CalDAV). Servers from your user file (`mail.*`), password from the secret `icloud` |
| `browser` | Zen (and Firefox, if installed) with extensions and privacy settings from the repo |
| `ai` | Local LLM |
| `freeai` | OmniRoute, a local gateway to the free tiers of AI providers, for `learn` (see *Which AI answers*) |
| `computeruse` | Claude Code can see the screen and use mouse and keyboard, only while you allow it: **Super+Shift+Escape** (again: stop; ends after 30 min; `● claude` in the bar, a click stops; an orange ring follows Claude's pointer and fades when it is done). Then ask Claude for what you want done. It stops when you touch mouse or keyboard; `computer log` shows what it did. Log in again after the first switch, so programs offer their buttons by name |
| `nspire` | hub Nspire: a TI-Nspire CX II calculator over USB: files, backup, screenshots, Python scripts (see *Calculator*); the emulator Firebird |
| `backupExternal`, `backupHomelab`, `backupCloud` | The three backup targets |
| `freshRoot` | `/` is wiped at every boot (see Safety) |
| `secureBoot` | Secure Boot and TPM unlock (read INSTALL.md section 5 first) |
| `remoteUnlock` | at boot, unlock the disk over SSH: `ssh -p 2222 root@<machine>` (wired network only) |

A feature that needs a secret cannot be built before `hub sec` has created the secrets file
and the secret is in it.

## Look

Black and amber, one monospace font (unless you pick others, below). `theme` is the theme manager: one palette
of eight colours (plus the 16 terminal colours) for every app (sway, waybar, kitty, tmux, fuzzel,
mako, eww, fastfetch, the lock screen, GTK, Qt, nvim).
Palettes: dark (default), light, nord, gruvbox, catppuccin, solarized, rose-pine, tokyo-night, midnight, moss, paper (light). Pick one by click in the
**settings window** (`Super+Shift+W` or `settings`), or `theme <name>`; `theme` alone toggles dark
and light. Each palette is a file in `config/palette/`: edit it and run `theme apply`; a new file is a
new palette. The settings window also picks the **wallpaper** from `~/med/img/wall`, as thumbnails
(or `theme wall <file>`); each palette remembers its own, so switching palette switches the wallpaper
too. **A palette from the wallpaper:** the settings window's button, or `theme wall-palette`, makes
the palette `wallpaper` from the current image (matugen) and switches to it; with the switch
`wallpal` on, every wallpaper change does it.
**The style** is the shape of everything, apart from the colours: `look style classic` is the flat bar over the
whole width, thin lines and title bars; `look style islands` a floating bar in three islands, layered surfaces
instead of lines, wider gaps, thin window borders and secondary text that reads in every palette. `look styles`
lists them; every style works with every palette, font and effect. A style is a folder, `config/styles/<name>/`
(sizes, launcher, notifications and lock screen in `style`, the bar in `bar.css`, popups in `eww.scss`, the
hub's apps in `gtk.css`): copy one to make another, `theme apply` shows an edit.
**Themes** bundle all of it: a style, a palette, its wallpaper, the fonts and the effects (blur, shadows, dim,
corners, how see-through the terminal is: `look term`). **hub Themes** (`Super+Shift+T`, `theme app`) draws each
as a small desktop over its wallpaper (filter: dark, light, yours, a style); a click sets everything at once
(`theme use <theme>`), and ***↶ back*** (`theme back`) brings the whole setup from before it back: style, palette,
wallpaper, fonts, effects, widgets. Once more, and you are forward again. In the classic style: `ophub` (the default)
and `midnight` (deep navy for coding: its own wave wallpaper, Inter and JetBrains Mono). In islands: `tide`
(midnight's colours, swells under a moon), `amber` (black and amber), `fjord` (nord, hazy ridges), `dusk` (rose
and plum, the sun behind dunes), `moss` (forest green) and `paper` (light, ink on warm white). A theme that names no
style is classic. **Edit** on a card opens the editor: style, palette, wallpaper, fonts, effects (blur, shadows,
dim, animations, lock screen, and corners and the terminal on sliders, any value) and the desktop (the widgets on the wallpaper on or off, the tidy
bar, app icons, the logo, media, one full bar, GTK and Qt colours); each part on, off or *as is* (the theme leaves it alone). Editing
one of the shipped themes makes it yours; *original* forgets your changes. *Copy* starts a new theme
from one, *+ new theme* from what you see now. On the command line: `theme set <theme> widgets off
term 85 palette nord …`, `theme copy <theme> <new>`, `theme edit <theme>` (the file in the editor),
`theme save <name> [<description>]`, `theme drop <name>`, `theme sets`; an edit of the theme in use shows at once.
A theme is a folder: `config/themes/<name>/theme` (palette=, wall=, ui=, mono=, widgets=on|off,
look="style=islands blur=on term=88 …"; its first comment is the description; what it does not name stays as it is) and
maybe its wallpaper (an SVG is rendered into `~/med/img/wall`); yours are in `~/.config/pal/themes/`. A palette can name nvim's colour scheme (`nvim=`; `pal` builds one
from the palette's own colours).
**The logo** (`logo/ophub.svg`: six nodes wired to a lit centre) follows the palette too: at the
bar's left end (a click opens the `menu`, a right click the settings window; `look logo`), at the top of
the learn, bkmarker and day windows' sidebar, as the docs page's icon, in `fastfetch`. With no
wallpaper chosen (or the chosen one deleted) the desktop shows the palette's own: the logo, quietly, in
the middle. Before the desktop it is fixed in black and amber (`pkgs/ophub-logo.nix`): under the boot
spinner (feature `splash`), on the installer's boot menu, as the icon `ophub` (`/etc/os-release`'s
`LOGO`); the login says "ophub NixOS".
**Every hub app is in the launcher** (`Super+Space`, type `hub`): hub Settings, hub Themes, hub Widgets, hub Learn,
hub bkmarker, hub Day, hub Screen Time, hub Docs, hub Nspire (feature `nspire`), each with its own icon from the same family (a dark
tile, the sign in light grey, one part amber; `logo/apps/`).

**Switches** (`look`, or click them in the settings window, pages *effects* and *bar and panel*): each part
can be switched off completely, and every app follows at once. `look` (or `hub look`) lists them, `look <name>
on|off` sets one.

| Switch | What it does (default) |
|---|---|
| `style` | The shape of the desktop: `look style islands`, `look style classic`; `look styles` lists them (classic) |
| `blur` | Blur behind the bar, popups, launcher, notifications and terminal, which become see-through (on) |
| `shadows` | Shadows under windows and popups (on) |
| `dim` | Windows without focus are dimmed (on) |
| `anim` | Animations: windows glide when they move or resize and fade in and out; changing workspace slides the old one off and the new one on, a higher number from the right (not to or from a fullscreen window). (on) |
| `speed` | How fast they are: `look speed snappy` (150 ms), `quick` (220), `normal` (300), `smooth` (450) or `slow` (700); also at the top of hub Themes, and a theme may carry one. `look speeds` lists them (normal) |
| `corners` | Rounded corners in pixels, of windows, popups and panels: `look corners 0` is square (8) |
| `lock` | Lock screen with the wallpaper blurred, a clock and the palette's colours; off: plain black (on) |
| `toolkit` | GTK and Qt apps in the palette's colours (they pick it up when they start) (on) |
| `osd` | A popup with the level when you press the volume, mic or brightness keys (on) |
| `compact` | The tidy bar: one status button, cpu and tray in drawers, indicators only while they matter; off: the full row (on) |
| `exams` | The next test in the bar, from a week before: calendar and WebUntis, with how ready you are (on) |
| `lessons` | At your first lesson of the day (WebUntis) a notification offers `mode school` and do not disturb; only a click switches (on) |
| `quick` | Quick settings in the side panel (on) |
| `notifs` | Notifications in the side panel, by app; off, a click toggles do not disturb instead (on) |
| `media` | What plays, in the bar (`media bar`, playerctl) and the side panel (on). The bar starts again by itself if it ever dies |
| `calendar` | A click on the bar's date opens a month with the agenda (on) |
| `overview` | `Super+X` shows every window (on) |
| `updates` | "update" in the bar when the machine is behind the repo; it only looks (on) |
| `vault` | "vlt" in the bar while the vault `~/vlt` is open; a click closes it (on) |
| `quiet` | Do not disturb from 22:00 to 07:00 (off) |
| `nudges` | Study reminders, and notifications about changes in WebUntis and eduvidual (on) |
| `day` | The morning page at the first use of a day (on) |
| `wind` | At night a notification asks to wind down: warm screen, the evening page; nothing by itself (on) |
| `sessions` | A notification before and at each study session (on) |
| `breaks` | A nudge after 50 minutes at the screen without a pause (on) |
| `notes` | After school a notification offers to note what the lessons were about, with WebUntis's entry filled in (on) |
| `sounds` | A focus block offers a sound: brown noise, rain, your music in `~/med/focus`; it stops with the block (on) |
| `plug` | Unplugged, a notification offers the power saver; plugged in, balanced again. The profile never changes by itself (on) |
| `track` | Counts where the hours go, for `day time` and the *time* widget (on) |
| `wsicons` | An icon per app on the bar's workspaces (on) |
| `logo` | The ophub logo at the bar's left end: a click opens the menu, a right click the settings window (on) |
| `pickers` | `Super+C` clipboard history, `Super+.` emoji (on) |
| `search` | The find box in the settings window (on) |
| `wallpal` | Each wallpaper change makes a palette from it (off) |
| `daily` | A random wallpaper from `~/med/img/wall` every day (off) |

**Fonts** (`font`, or the settings window, page *fonts*, which shows each font in itself): two
roles. `font ui <family>` is the interface font (bar, widgets, launcher, notifications, window
titles, GTK apps and the default sans-serif, which browsers and other apps use); `font mono
<family>` the terminal and code font (and the default monospace). Every app follows at once; `font`
shows both, `font list [--mono]` what is installed, `font reset` goes back to Share Tech Mono.
Installed for it: Inter, IBM Plex, Liberation, DejaVu, Noto, JetBrains Mono, Fira Code, Departure
Mono, unscii; more are a line in `fonts.packages` (`modules/desktop.nix`).

## Desktop

| Key | Action |
|---|---|
| `Super+Return` | Terminal |
| `Super+Space` | App launcher |
| `Super+Shift+Space` | `menu`: everything that is not "start an app" (see below) |
| `Super+Q` | Close window |
| `Super+H/J/K/L` | Focus; with `Shift`: move |
| `Super+1…` | Workspace; `Super+Tab` cycles |
| `Super+I` | Search everything by name (`seek`) |
| `Super+X` | Every window at once: click one or press its number (switch `overview`) |
| `Alt+Tab` | Next window in the same container (a tab or stack) |
| `Super+Escape` | Lock, sleep, log out, restart, off |
| `Super+F` / `Super+Shift+F` | Fullscreen / floating |
| `Super+R` / `Super+Shift+R` | Resize / move mode (`Esc` leaves) |
| `Super+C` / `Super+.` | Clipboard history / emoji (switch `pickers`) |
| `Super+Shift+Q` | The side panel: quick settings, media, update, power (also the bar's status button) |
| `Super+Shift+.` | The notification centre (the notifications of the side panel alone) |
| `Super+M` | Keep the pointer on this monitor, again to let it go |
| `Super+Alt+Up` / `Super+Alt+Down` | The focused window more or less transparent |
| `Super+Shift+E` | Leave sway (asks first) |
| `Super+T` | Toggle the dark and light palette, everywhere, instantly |
| `Super+Shift+T` | hub Themes: palette, wallpaper, fonts and effects as one choice; the terminal's see-through |
| `Super+Ctrl+W` | The widgets app (a window): where each wallpaper widget sits and what it shows |
| `Super+Ctrl+T` | The day: today's things, the evening close, where the hours went |
| `Super+Ctrl+L` | The learn window: today's plan, card review, writing, tutor, school books, the ABA and the Matura, topics, grades, stats |
| `Super+Shift+G` | Cards from the selected text, drafted to be checked (`learn grab`) |
| `Super+Shift+Y` | Translate the selected text: into German, German into English (`learn tr [language]`) |
| `Super+Ctrl+B` | bkmarker, your link library: search, videos, read later, ask Claude, discover, sort |
| `Super+Shift+B` | Save the link in the clipboard to bkmarker |
| `Super+Ctrl+S` | SSH: pick one of your machines and connect (`hub ssh`) |
| `Super+Shift+W` | Settings window: theme, effects, fonts, bar and panel, widgets, now (do not disturb, night light, power, mode, health), day, updates, features, apps, help |
| `Esc` / `q` | Close the side panel, settings window or calendar while one is open (in the settings window only `Esc`: `q` goes to its find box). Until it closes, other `Super` keys wait |
| `Super+F1` | The docs in the browser: everything on the machine, every key binding and command, this guide |
| `Alt+Ctrl+L` | Lock (`lock`; themed with the switch `lock`) |

**The menu** (`Super+Shift+Space`) has these sections: windows, search, restore, projects, modes, widgets, hosts,
services, notes, links, bookmarks, snip, card, minutes, mail, grab, qr, focus, remind, vault, clipboard, calc, emoji, pw,
audio, wifi, bluetooth, vpn, night, wall, kill, pass, apps, settings, setup, docs, keys, energy, power. The ones you used last come first. The less obvious ones:

- `links` opens one of the few quick links in `config/links`; `bookmarks` finds one in your link library (*Bookmarks*); `snip` copies a text snippet from `config/snippets`.
- `qr` shows the clipboard as a QR code, to get a link onto your phone (`qr <text>` in a terminal).
- `pw` puts a new 24-character password in the clipboard, for one paste.
- `vpn` connects, disconnects or picks a country; `wall` picks the wallpaper from `~/med/img/wall` (for the current palette);
  `kill` stops a process, heaviest first. `power`'s suspend hibernates after 2 hours when the `hibernate` feature is on.

**Scratchpads** toggle a floating window and start the app on first use:
`` Super+` `` terminal, `Super+Ctrl+N` note, `Super+Ctrl+C` calculator, `Super+Ctrl+A` agenda,
`Super+Ctrl+P` KeePassXC, `Super+Ctrl+M` music, `Super+Ctrl+E` mail. Spotify runs as a Wayland window
(`pkgs/spotify.nix`): under XWayland it could move itself to another monitor.

**Screenshots:** `Print` region → annotate → clipboard; `Ctrl+Print` whole screen → annotate → clipboard
(`shot region|screen`; Escape in the picker or the editor leaves the clipboard as it was);
`Super+Print` region → file; `Shift+Print` whole screen → file. Files land in `~/med/img/shot`. `Alt+Print` region → its text in the clipboard (OCR, `shot text`).
**Recording** (`rec`, `hub rec`): `Super+F9` screen, `Super+Shift+F9` region; the bar shows
**● rec** with the time, a click there (or the same key) stops it. Files land in `~/med/vid/rec`.

**Click by keyboard** (wl-kbptr): `Super+;` puts a label on every button and link, typing it clicks;
`Super+Shift+;` points anywhere (tiles, then halves; `Enter` moves, `g`/`h`/`b` clicks). Its colours follow the palette.

**Screen grab** (`Super+G`): select a region and get its `text` (OCR), `tex` (formula → LaTeX),
`qr` payload or `color` in the clipboard.

**Keyboard layer:** Caps is Esc when tapped, Ctrl when held. Hold Space and press:
`h j k l` arrows, `u i o p` Home/PgDn/PgUp/End, `n` Backspace, `m` Delete,
`a s d f` → `{ [ ] }`, `g` → `\`, `q` → `|`, `w` → `~`, `e` → `@`.

**Monitors:** `hub mon` opens a drag-and-drop arranger, which changes the layout only until the
next reload. `hub mon save <name>` stores the layout as a profile in `config/kanshi/config`, applied
automatically when those monitors are connected and again after every sway reload (a theme change
reloads sway). Profiles name monitors by make, model and serial, not by port, because a dock renumbers its ports.
Which monitor each workspace prefers is in `config/sway/output.conf`, named the same way.

**Wallpaper widgets**: welcome (the setup steps still open, with a guided setup button; it goes
away when everything is set up), agenda, tasks, focus, projects, system, net, markets, weather, music,
inbox, month, services, hosts (your machines, up or down), study (`learn`: cards due, streak, today's plan, tests), quote (hard words; a click shows the next), time (where today's hours went), ai (what you used of each AI). They show only on empty workspaces, each as small as its contents; the three places of a band (top, middle, bottom) sit side by side and never overlap: when one gets wide it pushes the middle one aside. With
colours from the palette (gains green, losses red, due tasks amber or red, a busy cpu amber).

**The widgets app** (`Super+Ctrl+W`, `widgets app`, also in the settings window) arranges them, in
a normal window (it starts floating; move it, resize it, tile it like any other). On the left is
**a map of the screen**: its nine places (top-left top top-right, left center right, bottom-left
bottom bottom-right), each with its widgets in their rows, as they stand on the wallpaper. **Drag a
widget** where it should be: onto another widget (it goes just before it, in the same row), onto the
free end of a row (the end of that row), into the place's empty part (a row of its own below), or down to *switched off*; drag it from there back onto the map to switch it on, or pick it from the **+** of a place. A click on a
widget opens it on the right: a switch, its place, ◀ ▶ (earlier, later) and *new row* do the same
from the keyboard (`widgets put|move|row` from a terminal); then the fields it shows in order (↑ ↓ to reorder, ✕ to hide one, "swap…" to put another field in
exactly its place, say the 1-month change where the intraday change was), the fields it could also
show (a click adds one), its options (days ahead, how many lines); above them a preview with live data. It
follows the two files below, so an edit by hand or by command shows there at once. The fields per widget:

| Widget | Fields (options) |
|---|---|
| agenda | time, title, end, location, calendar (days, max) |
| tasks | title, project, due, urgency, tags, id (max) |
| focus | mode, block, tracked |
| projects | status, name (max) |
| system | cpu, ram, disk, swap, temp, battery, load (one line, in your order), uptime, health, hosts |
| net | wifi, address, vpn, tailnet |
| markets | name, price, 1d 1w 1m 3m 6m ytd 1y (change), day (today's range), 52w (where it sits in the year's range), high (% below the 52-week high), spark (20 days) |
| weather | now, forecast (days) |
| music | title, artist, album, time, controls, player |
| inbox | text (max) |
| month | weekdays, weeknums |
| services | dot, name, state |
| hosts | dot, name, state, system, address |
| study | due, streak, plan, tests, lessons (WebUntis), homework (WebUntis and eduvidual), matura, weak |
| quote | text, author (every: minutes until the next one, 0 = only on a click) |
| ai | claude (5-hour and weekly limit, tokens per model), free (requests today per provider, against `config/ai/limits`), models (free models of the last 7 days). Also `aiuse` in the terminal. Claude's limits are as old as your last answer in Claude Code |
| time | study, code, talk, distraction (red: more than study and code), other, total, top |

The same from the command line: `widgets fields <name>` (what it can show), `widgets fields <name>
on|off|up|down <field>`, `widgets fields <name> swap <shown> <other>`, `widgets opt <name> <key>
<n>|+|-`, `widgets on|off|move|row <name> ...`, `widgets show|hide`. Both files are plain text:
`config/eww/widgets.conf` (where: `@<place>` lines, `--` a new row, `#!` off; `widgets edit`) and
`config/eww/fields.conf` (what: a widget's fields in order, then `key=value`; `widgets edit fields`).
Location for the weather (and `night auto`): `weather` in your user file.

**Keyboard layout**: `hub.keyboard = { layout = "us"; variant = ""; };` in the host's `default.nix`
(default German, no dead keys), then `hub switch`. It sets the console, the passphrase prompt at
boot, sway and X apps alike. The installer writes it for you.

## Modes

`mode <name>` enters a mode, `mode -` leaves it, `mode` alone asks (the current mode is listed
first, then **none**, which leaves it; the settings window's mode row has **none** too). The bar
shows the current one. Entering a mode first runs the previous mode's clean-up. A mode ends with the
session: after the next login a notification says which one was on and offers it again.

| Mode | For |
|---|---|
| `dev` | Editor on 1, browser on 2 |
| `school` | Notes, references, cards |
| `work` | Separate browser profile, work identity, personal noise off |
| `fin` | Vault open, quotes, ledger |
| `ops` | Homelab: host picker, deploy recipes |
| `hack` | Switches to the `hack` system profile (VPN kill switch, random MAC), lab network up, works in `~/hkng` |
| `meet` / `present` | Nothing pops up, the screen stays on |
| `game` | Full power, no interruptions |
| `battery` | Stretch a charge |
| `travel` | Untrusted networks: VPN forced and kept until you leave the mode, no local sharing, power saver |

A mode is one file, `config/mode/<name>.sh`, with an `up()` and a `down()` function. Add a file to add a mode.

## Projects

- `hub new <template> <name>` creates `<name>` in the folder you are in, with its own devshell and direnv, and always asks whether it gets a git repository (Enter: yes). `pj` lists the projects in `~/dev/<status>/`, so make code projects in `~/dev/active`.
  Templates: `py`, `quant`, `dsa` (coding problems with tests, `solve`), `node`, `c`, `go`, `rust`, `ndless` (C++ and C for the TI-Nspire), `pen`; `tex` and `typst` make documents in `~/doc` instead (see *Documents*).
  Libraries belong in the project's `flake.nix`, never in the system.
- `pj [query]` opens or resumes the project's tmux session (nvim plus a shell) and starts time tracking. tmux saves its windows every 10 minutes while it is open and brings them back after a reboot.
- In tmux, `Alt+h/j/k/l` moves between panes. In nvim `Alt+j/k` move lines instead; `Ctrl+h/j/k/l` moves between splits and panes, from the shell too (`prefix Ctrl+l` clears the screen).
- Word keys work the same in and out of tmux (Claude Code, zsh, nvim, bash/python prompts): `Ctrl+Backspace` deletes the word before the cursor, `Ctrl+Delete` the one after, `Ctrl+←/→` jump by word.
- `pj -s [plan|wip|paused|done]` sets the status of the project you are in; `pj -l` lists all. Done projects sort last.
  `done` moves the project to `~/dev/finished`; any other status on a finished project moves it back to `~/dev/active`.
- `pj -n` opens the notes of the project you are in (`~/doc/notes/projects/<name>.md`).
- `hub svc up|down` runs the project's services (Postgres, Redis, …) declared in its `devenv.nix`.
- `hub agent <name> [command]` runs a coding agent in its own git worktree, jailed: it can write only there and cannot see your home, SSH keys, vault or secrets.
- `hub report` shows the week's tracked time by mode and project.
- Commits are SSH-signed, and a pre-commit hook blocks commits that contain secrets.
  Folders `~/dev/work`, `~/doc/work` and `~/doc/school` use their own git identity.
- In nvim, Python uses the project's `.venv`: a uv project's packages resolve and complete (`uv add` in a terminal is picked up by itself, `:UvSync` by hand).
- In nvim: `<leader>oh` hub menu, `<leader>os` project status, `<leader>oc` quick capture, `<leader>ov` an older version of the file from the snapshots, side by side as a diff (`do` takes a change over, `q` closes it), `:Hub <recipe>`, `:Ask <question>` (`<leader>h` is git hunks).
- In nvim, Nix files complete the real options of this machine (NixOS, Home Manager, `hub.*`), packages and `lib` with their docs on `K` (nixd evaluates the flake; `git add` a new file first). They also have snippets shaped like this repo: `mod`/`modopt`/`hm` a new module, `svc`/`timer`/`hmtimer` systemd units, `live` a live-linked config file, `sops`, `feat`, `wsa`, `flake`, `devshell` and more (all in `config/nvim/OVERVIEW.md`; own snippets live in `config/nvim/snippets/`).

Shell: `Ctrl+R` searches history (atuin), `cd <fragment>` jumps to a known directory when the
path does not exist, `mkcd`, `x <archive>` extracts. Tab completes options and arguments of
most commands (carapace) in a fuzzy menu, and of every hub command: `hub fea<Tab>`, `hub feature on <Tab>` (the
features, with their state), `look <Tab>` (the switches), `theme <Tab>`, `widgets move clock <Tab>`, `learn add <Tab>`
(subjects), each with what it does. It is read from each script's usage lines (`config/zsh/complete.py`), so a new
command or subcommand completes as soon as its header says so. `ls` is plain lsd; `ll`/`la` the long list (with hidden files: `la`) and a git status column. Aliases: `g` git, `lg` lazygit, `v` nvim,
`t` task, `nd` nix develop, `nrs` `hub switch`, `del` moves files to the trash instead of deleting (`trash-restore` undoes).

## Notes, tasks, focus

- `Super+N` captures one line into `~/doc/notes/inbox.md`. Start it with `t ` and it becomes a task instead (the prompt says so).
- `hub triage` empties that inbox line by line: make it a task, move it to today's note, delete or keep.
- `hub review` writes the weekly review note (tracked time, finished tasks, commits per project,
  open projects) into `~/doc/notes/weekly/` and opens it.
- `remind 25m "call back"` or `remind 17:30 "leave"` notifies you later; `remind list` shows what is
  pending, `remind rm <n>` takes one away. They survive a reboot (see *The day*).
- **Dictation** (feature `minutes`): `Super+F11` starts listening, again stops, and what you said
  is typed into the focused window. Local; it shares the speech model with meeting notes.
- `Super+Ctrl+D` opens today's daily note; `note find` searches all notes. `~/doc/notes` is also an Obsidian vault.
- `focus [minutes] [subject]` starts a focus block: notifications held, distracting sites blocked,
  time logged. `focus stop` ends it early. The blocked sites are `hub.focus.sites` in the host file.
  A notification offers a sound for the block: *Brown noise*, *Rain* (both made on the spot, nothing streamed) or
  *My music* (the files in `~/med/focus`, shuffled); it stops when the block ends. `focus sound brown|rain|music|off`
  any time; `look sounds off` and nothing is offered.
- Calendar (feature `calendar`): `Super+Ctrl+A`; the next event shows in the bar.
- **Mail** (feature `mail`): `Super+Ctrl+E` or `email` opens aerc (writing in nvim); the bar shows the unread count.
  The account comes from your user file (`email`, `mail.imap`, `mail.smtp`).
- **Thunderbird** (app `thunderbird`): set up the account in the app (password: the app password
  from the secret `icloud`; Thunderbird keeps it itself). ophub fixes its folders at every switch:
  sent mail, drafts and trash go to the server's folders (`mail.sent`, `mail.drafts`, `mail.trash`
  in your user file), so mail sent from Thunderbird shows in the Sent folder on your phone too.
- **Flashcards:** copy the answer (a selection, or a formula with `grab tex`), press `Super+Ctrl+F`
  and type the question. The card lands in `~/doc/learn/inbox.md` and is reviewed with the rest
  (see *Learning*).
- **Meeting notes** (feature `minutes`): `Super+F10` starts recording your microphone and what you
  hear; press it again to stop. The transcript lands in `~/doc/notes/meetings/`, with a summary on
  top when the feature `ai` is on. The first run downloads the speech model (about 470 MB).
- **Phone** (feature `phone`): pair from the tray icon. Clipboard and files (into `~/dl`) then move
  between phone and laptop, the phone is a touchpad and keyboard, *find my device* rings the laptop
  even when it is muted, and commands you add in the KDE Connect window run from the phone. An iPhone
  is connected only while its app is open, and Apple lets it pass on neither notifications nor media
  control; Android does both. On untrusted wifi the link is blocked, at home it is back by itself.

### The day

`day` (`Super+Ctrl+T`) is the window that guides through the day. A day runs from 05:00 to 05:00, so a late
night still belongs to the day before. Its pages are down the left side, `Ctrl+1` to `Ctrl+6` (`Ctrl+Page Up/Down`
the one beside); `Ctrl+F` is the line on *Now*. Escape first leaves a field, then closes the form under the week, and
closes the window last; typed text in *Morning* or *Evening* it names first (a second Escape closes), and that text waits
while you look at another page. `Ctrl+Z` takes back the last change to the plan. *Week* goes back to earlier weeks with `‹`.

- **Now** is what it opens: on top what to do now (the lesson, the running or next session, "free until
  16:00") with a button for it and what comes next; the line to type into, which says what it understood
  ("mathe on Friday, 16:00, 45 min"); today by the hour (school as one row, calendar, sessions, reminders);
  today's things, which you can tick off there; tests, homework; tomorrow, open tasks and habits; small at
  the bottom the other apps and a *mode* menu. A session past its time says *missed* and offers *tomorrow*;
  one that runs into the wind-down says *past 22:30*. Done or skipped by mistake: click the word, it is open
  again. "How did it go?" has a `–` for "do not ask".
- **The line** takes `mathe 16:00 45`, `englisch fri 17:30 1h weekly`, `remind 18:00 call mum`, `remind 5h tea`
  (in five hours), `remind 07:00 daily vitamins`, `habit read`, `t buy paper friday` (a task, due by the day at its end). A bare number is the length
  only right beside the time (`mathe 16:00 kapitel 3` has the topic "kapitel 3"); short day words (`fr`,
  `so`, `do`) count right before the time or at the end, elsewhere they are words of the topic.
- **Plan** is the week: all-day events as a thin line over the days they span, then each day with school,
  calendar, sessions and reminders in their own colours, the topic on a second line. `+` adds a session on a
  day, a click on one opens the form under the week: change, move, skip, done, delete. *every week* repeats
  it; for a weekly one *Save this one* (Enter) changes only that week, *Save from here on* that week and the
  later ones, never the weeks before; unticking *every week* there ends the series. A click on a reminder
  opens it the same way (a daily one: delete only that day, or all). `plan` under a day proposes
  sessions in the free time: today from the study plan of `learn`, other days from the steps up to your tests.
  Free time starts an hour after school (without school at 10:00) and ends at 21:30 or the wind-down.
- **Sessions.** A notification 10 minutes before and at the start offers *Start*, *+10 min*, *Skip*. Starting
  one is a `focus` block (notifications held, sites blocked, time logged) with the study window. The bar
  shows `● mathe 23m`, else the next one. At its end: a 10 minute break, and *good, ok, hard* (hard offers
  it again in two days). From 18:00 one notification offers to move missed ones to tomorrow.
- **Week** (it opens on Sunday evening): minutes planned and done per subject, how it felt, habits, screen
  time, tests ahead.
- **Reminders** (`remind`) are kept with the plan, so they survive a reboot; `daily`, `weekdays`, `weekly`
  repeat them. Everything is quiet in the modes present, meet and game.
- Sessions, reminders and habits stay on this machine (`~/.local/share/hub/day/plan.json`): they are not
  in khal and not on the phone.

- **Morning**: at the first use of a day (until 18:00) a notification offers it (*Open the morning page*; it never opens by itself; Sundays from 17:00 one offers the week): tests, lessons, calendar, homework, the study
  plan and your open tasks. Pick today's things, typed or with `+`, as many as you like (Enter goes to the next line, a new one comes as you type; Enter on the empty last line starts the day). They become tasks with the tag
  `next`, which puts them at the top of the *tasks* widget; a new one is due today. What was not done yesterday is filled in already.
- **Evening** (`day close`, `hub shutdown`) opens when you choose to wind down, unless you closed the day before.
  It shows the day's sessions (missed ones go to tomorrow with one button) and the habits to tick.
  Each of them is *done*, *tomorrow* or *later* (it stays a task, off the list); the inbox line by line
  (task, note, delete, keep); one line about the day. It is written into `~/doc/notes/daily/<day>.md`.
- **Time** is the focused window, looked at every 10 seconds, as study, code, talk, distraction or other.
  It stops after 3 minutes without a key or the pointer and while the screen is locked. The rules are
  `config/day/rules` (`day now` says what a window counts as, `day rules` checks the file; for a browser a rule
matches the page's domain too, and a page no rule names counts by its domain). Kept are the app,
  the category and the project or site, in `~/.local/share/hub/time`, on this machine only; never a
  window's title. `hub review` has the week.

**The wind-down** is only ever offered: at 22:30 (23:30 before a day without lessons, as WebUntis says: weekends,
holidays, a day off; without the WebUntis cache, Friday and Saturday) a notification asks *Wind down now?*
with *Wind down*, *30 min later* (it asks again then) and *Not tonight*. Ignored, it does not ask again that night.
Only *Wind down* (or `day wind now`, at any hour) changes anything: a warm screen (feature `nightlight`) and the
evening page, until 05:00 or `day wind stop`. No site is ever blocked by the clock (only by a `focus` block you start).
`day wind at 22:00 00:30` sets the times. When it ends, the night light goes back to what it was before (off, unless
you had switched it on or to `night auto`).

Each can be switched off: `look day off`, `look track off`, `look wind off`, or the settings window,
*day*. In the modes present, meet and game, and while you are away, nothing asks. `day watch`, started by sway, does all this; a
slow sway or a dead swayidle does not stop it, and `hub health` says when it is not running (`day watch running`).

## Learning

### Which AI answers

Easy text work goes to a free model first: lessons typed as text, starter cards, vocabulary, fixing weak cards, form drills,
pretests, translation texts, marking short answers. Claude answers everything else (photos and files, essays, mock exams,
the tutor, books, the ABA), the subjects in `hard =` (`learn conf`; mathe, physik, chemie, latein), and whenever no free
model gives a usable answer. `learn ai` shows who answered. Always Claude: `ai = claude` in `learn conf`, or pick a Claude
model in the window. Free providers may store what you send them and train on it.

Free models need an account, once:
- **OmniRoute** (feature `freeai`): after `hub switch`, open http://127.0.0.1:20128, set a password (do not skip it; the
  one-time token: `docker logs omniroute | grep BOOTSTRAP`) and add API keys of free tiers (Google AI Studio, Groq,
  OpenRouter, Cerebras …). It runs only while something uses it: the first request starts it (a few
  seconds' wait), 15 idle minutes stop it again. Do not connect your Claude or other paid accounts, or browser sessions: that can break their terms.
  `auto` may pick any provider that is switched on there, including ones that need no key (AI Horde runs on strangers'
  computers): leave only those on that may read your lesson notes and code, or make a combo of your own.
- **OpenCode**, the second choice, with its own free models: `opencode auth login` (OpenCode Zen).
  OpenCode itself uses OmniRoute by default (`config/opencode/opencode.json`, models `omniroute/auto/*`): no login needed.

**How much is used:** `aiuse` (and the *AI* widget): Claude's 5-hour and weekly limit and tokens per model, and the
requests per free provider through OmniRoute, against the daily limits in `config/ai/limits` (published figures, correct
them). Claude's limits come from its status line (below).

**Claude Code's look:** `theme` writes the palette as a Claude Code theme (`~/.claude/themes/hub.json`), so open sessions
change colour with the desktop. The status line shows folder and branch (`±3` changed files), model and effort, how full
the context is, the 5-hour limit with the time until it resets, and the week's; narrow windows drop the least important.
"cache cold, 120k to reload": you were away so long that the next message pays for the whole conversation again; `/clear`
(new topic) or `/compact` first is cheaper. Both are set once in `~/.claude/settings.json`:
`"theme": "custom:hub", "model": "sonnet", "statusLine": {"type": "command", "command": "aiuse statusline", "refreshInterval": 60}`.

**Claude Code's plugins** save usage and add skills. On a new machine, once:
`claude plugin marketplace add ~/tec/nix/config/claude`, `claude plugin marketplace add DietrichGebert/ponytail`, then
`claude plugin install` each of `hub@ophub`, `ponytail@ponytail`, `frontend-design@claude-plugins-official`,
`context7@claude-plugins-official`. Off again: `claude plugin disable <name>`. New chats take a change, open ones do not.

| Part | What it does |
|---|---|
| `rtk` (`hub`) | Shortens what commands print before Claude reads it. `rtk gain` shows what it saved |
| Explore on Haiku | Big searches and long files are read by a small model that reports back (`.claude/agents/Explore.md`) |
| `/hub:grill-me` | Claude asks you about a plan until nothing is open, before any code |
| `hub:diagnosing-bugs` | For hard bugs: reproduce it reliably first, then find the cause (Claude takes it by itself) |
| `ponytail` | The smallest change that fully works; `/ponytail lite`, `ultra`, `off`. Its band above the prompt: `/ponytail band off` |
| `frontend-design` | Web pages that do not look generated (by itself) |
| `context7` | Current documentation of libraries; your question about the library goes to their server |

`learn lesson mathe "Kettenregel, kommt zur Schularbeit"` enters a lesson from the terminal; what you say about a test is
listed in `learn brief`.

`learn` is the study system: school subjects, coding, quant and finance. **The window** is
`Super+Ctrl+L` (`learn app [page]`, or *Learn* in the launcher, `Super+Space`); everything also works in the terminal.

The window has a sidebar of pages, `Ctrl+1` … `Ctrl+0` (all but Library; `Ctrl+P` is the Planner, `Ctrl+H` Homework, `Ctrl+U` eduvidual, `Ctrl+L` ABA, `Ctrl+M` Matura; `Ctrl+K` goes to any page by name and finds things to do: start the next block, add a test, put a lesson in, a focus block, a drill; Up/Down choose), in four groups: **study** (Today, Planner, Homework, Review,
Practice, Write, Tutor, Books, eduvidual), **matura** (ABA, Matura), **material** (Topics, Cards, Library) and **progress** (Grades, Stats). The number on *Review* is the cards waiting, the one on *Homework* what is to do.
Coming to a page puts you in its field (Cards and Library: the search, Write: the text, Tutor: the message); `Ctrl+F` or `/` is the search on Cards, Library and Topics. `Escape` leaves a field, then a form or a page behind another, then a running review (to Today); it closes the window only after saying what would be lost (a text, a message, a drill), and a second `Escape` then closes. In a narrow window (half a screen) the sidebar shows only its signs and Today's two columns go one under the other.

**All, School, Quant.** The switch at the top of the sidebar (`Ctrl+Tab` goes round) decides what the whole window shows:
*School* has only the school subjects, with books, marks, languages and essays; *Quant* only quant and coding, with interview
questions, mental maths, market making and the Blind 75 (Homework, Books, eduvidual, ABA, Matura and Grades are hidden). Today's plan, its tiles and streak, the
cards, topics, library and stats follow it, and the choice is kept. Opening something of the other half goes back to *All*.

| Page | What is on it |
|---|---|
| Today | tiles (cards waiting: click to review, today's reviews, streak, days to the Matura, memory, level); *start* begins the plan's next block; `+ lesson`; *practice*; ⋯ (plan again, weekly report, settings); the plan, what is left first (▶ start, ↑ earlier, ✓ done, skip; a skipped block can be brought back). Every block opens on the page it belongs to (cards in Review, interview questions and pretests in Practice, blurts in Write) and counts as done when the work there is, so you can stop and go on later; then Today asks for one line learned and one still unclear. Under the plan the weakest topics and the reviews of the week ahead; on the right the tests coming up (`+ test` puts one into the calendar; the same test twice is refused), homework (when the plan has homework blocks, only what is not in it), school today, goals, 25/50-minute focus blocks. If `learn` cannot read Today it says so with *try again*; a card file it could not read is named under the plan |
| Planner | *Tests*: every test in the calendar; its name or *prepare ›* opens the test's own page (`learn app test` opens the next one): a chat with Claude about the test, and beside it (*material ›* shows or hides it; drag the line between them) everything else. In the chat you say what comes, paste photos of the Stoff (Ctrl+V, or 🖼 for a file), or let Claude look: it goes through eduvidual, your homework, what the teacher wrote down and the school books, opens the files and book pages it needs, and says where it has it from; what it settles on becomes the test's material and topics. Then it explains, quizzes you one question at a time and checks your answers; once it has checked three or more answers on a topic it gives a score, which counts like a blurt (the topic's mastery, how ready you are, when the topic comes back). What it opened is linked under its answer (a book's page opens in Books), your photos show as small pictures. Its suggestions for what to say next are buttons under the chat, and ▶ buttons are things to do it offers (make the cards and practice test, a blurt, a sheet, review the cards); *cards from this chat* turns the conversation into cards to keep or drop, *new conversation* starts over (the material stays). A message you began stays with its test when you switch to another, and the Planner shows where each test's conversation stands (*go on ›*). Enter sends, Shift+Enter is a new line, *stop* takes your message back. Beside the chat: today's step, its cards, a practice test, a blurt, *quiz me*; the material, ticked for *make cards + practice test* (and *add files…* of your own); its topics with how well you know each (*learn* ▾: ask in the chat, learn it, its cards, a blurt, a sheet); what you made for it and the subject's homework; the steps up to the day. On the Planner each test shows its topics (*choose*), how ready you are (the mean mastery of its topics), and the steps up to the day: learn, write down what you know, practice tasks, check again, every card once more. Every test has ⋯: change its name, day, subject or note, or remove it (one of WebUntis is only hidden here; *show again* below the tests brings it back). It is worked out anew from your mastery every day, and the day's step is in Today's plan. The *Timetable* comes from WebUntis (below); without it you click your subjects per day together. After school Today asks what you did in each, and the plan goes over what you had and what comes next. *Goals*: study time, cards, exercises or interview questions a week; Matura topics begun, mastery or Blind 75 problems by a day; with where you should be now, also on Today |
| Homework | everything to do from WebUntis and eduvidual and what you put in yourself (`+ homework`, for what was only said in class: *remove* takes it away again), by when it is due (the buttons at the top show one of them). Tick it off here; *open* leads to the assignment on eduvidual, where you hand it in, and what you handed in is ticked by itself. An assignment that is announced in WebUntis too (the same subject and day, and the text fits) is one entry. An assignment's files are there to open, for cards or to ask about; *ask the tutor* gives a hint. What is more than three days late is folded away under *earlier* (*tick them all*) |
| eduvidual | your courses and their material (below) |
| ABA | your abschließende Arbeit: what is next, the topic for the portal, the Begleitprotokoll, the paper, a reader for your sources, a viewer for your data, Claude as a critical supervisor (see *Matura and ABA*) |
| Matura | which subjects to take, as plans side by side with what the rules say; the days that count; what your marks would give (see *Matura and ABA*) |
| Review | the card; `j k l` say how sure you are, Space shows the answer; each grade button shows the pause it would give (again 5m, good 9d…); `u` or *undo* takes the last grade back (again: the one before); a key pressed while the next card comes counts for it; a session bar; at the end the cards you did not know this time, with their answers; when the cards cannot be read it says so (*try again*), never "nothing due"; say, edit, suspend. The list at the top has the subjects, and the topic you came from |
| Practice | every drill as a tile with your record, done in the page itself. *Interview questions* (Fermi, probability, expected value, brainteasers): write your answer with its working, ask for a hint, Ctrl+Enter has Claude mark it; then the solution in steps, *keep as a card*, *ask the tutor*. A Fermi estimate is marked by its order of magnitude. Each kind has a level from 1 to 5 that follows your answers (up with a right one without a hint, down with a wrong one), and the questions with it; *What you need most* asks your weakest kind. The *mock interview* is 30 minutes with an interviewer who pushes back, then a written debrief that counts for the levels; one you leave is kept (*go on where you left it*, the minutes left with it). *Weak spots* drills the sums you are slowest at (7×, ÷8, 15%…). The *mock Matura*: Claude writes it, the clock runs (also while the window is closed), you hand in photos or typed answers, it is marked per task. *Mental maths* against the clock, *market making* on hidden cards (with a debrief), *today's move*, French, Latin and English forms, translations with your version next to the text, the *Blind 75*. Enter goes on (also *try again* after a failure), Esc goes back (asks first when what you wrote or a running drill would be lost) |
| Write | blurt, Feynman or an essay (with its task), with a timer and word count, and the feedback next to it; Ctrl+Enter checks it |
| Tutor | a chat about a topic: Socratic (leads you there), explain-then-check, or quiz me. Each topic and manner has its own conversation, kept after the window is closed (two weeks): picking it again shows it and goes on. *new chat* starts it over. When Claude does not answer, your message goes back into the field. *cards from it* turns the conversation into cards |
| Books | your digi4school books, page by page. The page gets the room: the left panel (☰, Ctrl+B; it folds away when a book opens, unless you opened it with a book open last time) has your books with covers (this school year first, older years folded), the book's contents (and the pages you marked), all pages as thumbnails and *Find* (Ctrl+F: words on the pages kept here, marked on the page); in a narrow window only one of the two panels is open at a time and the tools lie under the page; the right panel (Claude, C) is a conversation about the book: Claude sees what is on screen (the page, or both pages of a spread) with your marks, remembers what you talked about (also after closing the window; ⋯ › *New conversation* starts over), looks up other pages of the book by itself, and the pages it names are links. Buttons for explain, a hint, check my answer, mark what matters, summarise, quiz me; *Stop* ends an answer. The box tool (A): drag a box around a diagram or a task and ask about just that part. *mark it on the page* has Claude highlight, box, circle and label things on the pages you see: they show in digi4school too, and *Claude's marks* (◉) hides or removes them. **Read / Edit** (Ctrl+E): a book opens for reading, where nothing you do changes a page (a click opens a sticky note; Claude still marks when you ask it to); *Edit* brings the tools: pen, highlighter, box, text, sticky note, eraser, colour and line, undo. Sticky notes and texts (in Edit): drag one to move it, click it to edit (text, colour, size, *open on the page* for a note, handwriting or print for a text, delete; Ctrl+Enter saves, an empty text deletes); your marks are synced with digi4school, so they show in the browser too. Two pages side by side as in the book (the spread button, D): the even page on the left, page turns go by two, the page box shows both numbers (72–73), and your tools work on the page you click. A book whose file has no printed page numbers: Claude reads one off a page the first time, so the numbers are the ones in the book. Keys: ← → (Space, Backspace) turn pages, Home End, Ctrl+G a page, Ctrl+E read or edit, V A look and ask about a part, P H B T N E the editing tools, Ctrl+Z undo (also after turning the page; one eraser drag is one step), Ctrl+scroll zooms where the pointer is (Ctrl ± around the middle), the middle mouse button (or the left one with the hand) moves the page, F focus (the page alone), Esc back |
| Topics | subjects with their mastery and cards due; per topic its mastery, where class is (*not yet*, *in class*, *taught ✓*: click to move on), cards, blurt, tutor and ⋯ (write a card, cards from a file, image cards, starter cards, pretest, cram, sheet, resources, edit); a mixed sheet and a mock Matura per subject |
| Cards | every card: `+ card` writes one (basic, both ways, typed, explain), search, filter (due, new, leeches, suspended, by kind), details, edit, suspend. *drafts*: cards Claude made (from a book page or chapter, a file, the chat, starter cards) wait here: untick, change (kept at once), keep; a card you have already comes unticked as *you have it*, and keeping skips doubles. *image cards…* opens a page where you draw boxes over a diagram's labels (Esc goes back) |
| Library | every sheet, mock exam, essay, blurt, resource list and coach note, to open; by kind and subject |
| Grades | your school marks: the average per subject (weighted: a Schularbeit counts 2×; only this school year's, from 1 September, the years before as one line below), and what the next one needs for the grade you want; a click on a mark can remove it |
| Stats | for 7, 30, 90 days or a year, against the period before, in tabs. *Overview*: time studied, days, reviews, remembered %, exercises, score; time per day (school and quant, with your goal), both halves side by side, a heatmap. *Subjects*: a table (time and its change, reviews, due, mastery, topics and Matura topics begun, mark, next test, when last) and how mastery moves. *School work*: the scores of blurts, essays, sheets, translations and mock exams, the Matura pool, marks. *Quant*: interview questions by kind (level, score, time, hints), mental maths runs, the sums that take you longest, mock interviews, market-making P&L, Blind 75 by category. *Memory*: remembered %, where your cards stand, calibration, time of day, reviews ahead, badly written cards, the Anki export. *Errors*: why and where, the log (add your own). *Activity*: everything you did, and the achievements. *Report*: the weekly report, what went well, what slipped, three things for the next week (the one after checks them) and settings to accept; Today says when it is due. Point at a chart for its numbers |

Your material lives in `~/doc/learn`, as plain Markdown next to your notes:

- one folder per subject (`mathe deutsch englisch latein französisch physik chemie biologie
  geschichte geografie wirtschaft psychologie religion musik epwa coding quant`), made by `learn init`.
  Names keep their ä ö ü ß; typing `franzoesisch` finds `französisch` too. A subject you only have
  later is hidden until its first day with a line in `learn.conf` (`later.biologie = 2027-09-06`):
  no topics, no plan, no marks, while cards and books you have of it still work;
- `<subject>/topics.md` lists the subject's topics, one `- name` per line. `[matura]` marks a
  topic from the Matura pool. The starter lists are general (the SRP competences for maths), so
  change them to match your school. `- [>] name` is what class is doing now, `- [x] name` what
  class has done (`learn class mathe/integralrechnung`, or the *not yet* / *in class* / *taught ✓* button on the *Topics* page);
- `<subject>/<topic>.md` holds your notes and cards on a topic (`learn edit mathe/integralrechnung`).

**Cards** are lines in those files, so a card stays next to the notes it came from:

| You write | You get |
|---|---|
| `front :: back` | a card |
| `front ::: back` | two cards, one each way (vocabulary) |
| `question ::? model answer` | an *explain* card: you answer in words, and Claude marks your answer |
| `a sentence with a {{gap}}` | a cloze card for each `{{gap}}` (braces inside are fine: `{{$e^{x^2}$}}`; in a formula a gap stands alone: `$E = {{mc^2}}$`) |
| `Q:` then `A:` lines, up to a blank line or the next `Q:` | a card with several lines |
| `aller, nous, présent ::= allons` | a *typed* card: you type the answer, spelling counts (accents only: "almost"). Several right answers: `a / b` |
| `[[occlude images/zelle.png x y w h]] :: Mitochondrium` | an *image* card: every box on the picture is covered, you name the orange one. Draw the boxes in the window (*Cards* › `image cards…`) (`learn occlude <image> <subject>/<topic>`), don't type them |

A line is taken as written: `1. Weltkrieg` and `-5 °C` keep their number and minus; only a list's
`- ` in front goes. A card you have already (the same question in the same topic) is not added twice:
`learn add` and the drafts say so.

They are scheduled with **FSRS**, the spaced-repetition algorithm modern Anki uses. A card you
know comes back after 3 days, then 11, 35, 100, and counts as due for that whole day (from 4 in the
morning), not only from the hour you last saw it; a card you forgot comes back in a few minutes,
also at the end of a session.
`learn review` (or the *Review* tab) goes through what is due, mixing subjects (interleaving):
Space shows the answer, then 1 again, 2 hard, 3 good, 4 easy. `e` edits the card, `a` reads it aloud
(French, English, German, Latin; `learn voices` fetches natural voices, otherwise espeak). Changing a
card's back keeps its history; changing its front makes it a new card.

- **How sure are you?** Instead of Space, press `j` (unsure), `k` (fairly) or `l` (sure) before the
  answer shows. `learn stats` then compares how sure you were with how often you were right. Being
  well calibrated matters in exams and in quant interviews.
- **Leeches** are cards you have forgotten 4 times or more. Review warns you about them, and
  `learn leeches fix` has Claude rewrite or split each one (you confirm). A bad card costs more time
  than anything else.
- **Your own scheduler.** After about 1000 reviews, `learn optimize` fits the scheduler to how fast
  *you* forget (saved in `~/doc/learn/fsrs.json` only when it predicts better).
- **Topics come back too.** A blurt, sheet, essay or mock exam score decides when that topic is due
  for another blurt: weak in 2 days, good in a week or two, doubling while you keep it up. The plan
  adds those (*recheck*) and `learn topics` shows when.

**Today's plan** (`learn`, the *Today* tab) is made fresh every morning from:
- cards due;
- homework due by the day after tomorrow (WebUntis, eduvidual, your own);
- tests in your calendar and in WebUntis in the next 3 weeks: an event whose title has Schularbeit, SA, Test,
  Prüfung… and the subject (Mathe, D, E, L, F, Ph…). Write the topics into the event's
  description, and the plan revises those. The day before, a *cram* block goes through every card
  of it once more;
- your ABA: a block at the weekend, and every day in the two weeks before one of its deadlines, with the next step;
- what class is doing now (`- [>]` in `topics.md`): learning it the same day is when it sticks
  best (*class*: put the lesson in if there is nothing yet, blurt it, review its cards);
- your weakest topics;
- Matura topics you have not started, those class has done first (new material too: what school
  has reached comes before what it has not);
- topics due for another blurt;
- what you noted as unclear after a block (`learn go` asks one line "learned" and one line "unclear"
  when a block ends);
- on Sundays, a mixed sheet over the last four weeks;
- a coding or quant block every day.

A block of new material starts with a **pretest**: 5 questions to guess before you read up.
Guessing first makes the reading stick, even when the guesses are wrong.

It fills `goal` minutes (`learn conf`; 120 to start) with 25-minute blocks, never the same
subject twice in a row. `learn go` starts the next block: a `focus` block with the block's
subject, so the time is tracked, plus the block's activity. Change the plan with
`learn plan skip|done|up <n>`, `learn plan add <kind> <subject>/<topic>`, or `learn plan redo`.

**With AI** (Claude, `claude -p`, or a free model for the easy ones: *Which AI answers* above; school subjects in German, the rest in English). What you type in the editor (blurt, Feynman, essay, translation, lesson) is kept in
`~/.cache/learn/unsent/` until Claude's answer is stored; when Claude fails, `learn` says where it is and the command that sends it again):

| | What it does |
|---|---|
| `learn blurt <subject>/<topic>` | write down everything you remember, without looking. Claude compares it with your notes, lists what is missing and what is wrong, logs the mistakes and offers cards for the gaps |
| `learn feynman <subject>/<topic>` | explain it as if to a 12-year-old; Claude points out gaps, jargon and vague steps |
| `learn sheet <subject>/<topic> [n]` | a practice sheet as a PDF (Matura-style for school subjects), with worked solutions and marking points at the end. It includes tasks on what you got wrong recently |
| `learn sheet check <subject>/<topic> <photo>` | marks your handwritten solutions (a photo works): points per task, the exact mistake and why it happened |
| `learn cards <pdf\|notes\|photo\|url\|-> <subject>/<topic>` | cards from material, including photos of handwritten notes |
| `learn ocr <photo> <subject>/<topic>` | handwritten notes typed into the topic file, with cards |
| `learn tutor <subject>/<topic>` | a Socratic session: it asks, gives hints, never just the answer. Say "card" to keep a point |
| `learn find <subject>/<topic>` | the best free resources (an explanation, a video, practice with solutions) → `<subject>/resources.md` |
| `learn grade "<question>"` | marks any worded answer |
| `learn pretest <subject>/<topic>` | 5 questions to guess before you study a topic; they become cards |
| `learn sheet mixed [subject]` | a mixed sheet over everything from the last 4 weeks, with no headings telling you which method fits (the hard part in an exam) |
| `learn essay deutsch\|englisch\|französisch [file] --task="…"` | marks a writing task by the Matura criteria (Deutsch: Inhalt, Textstruktur, Stil und Ausdruck, normative Sprachrichtigkeit; English B2: Task Achievement, Organisation, Lexical and Grammatical Range and Accuracy), with a grade, every mistake and its rule, and a revised version → `<subject>/essays/` |
| `learn exam <subject> [minutes]` | a full mock Matura as a PDF, modelled on the SRP format (maths: Teil 1 and Teil 2), with the marking key; offers to start a focus block for the whole time |
| `learn exam check <subject> <photos…>` | marks it like an examiner: points per task, a grade, a score per topic (into mastery), the mistakes into the error log |
| `learn codecards <file\|folder>` | cards that train reading your own code: what does it print, its complexity, what breaks |
| `learn move [symbol]` | your watchlist's biggest move today: you explain why, Claude checks the news and teaches the concept behind it |
| `learn coach` | reads two weeks of logs (when you remember best, what you skip, which mistakes repeat, confidence) and suggests next week's changes and new settings, which you accept or not → `~/doc/learn/coach/` |

**Your school books** (digi4school). `learn book login` once (email and password, kept encrypted
with your age key in `~/.config/learn/digi4school.age`); then the *Books* page, or:

| | What it does |
|---|---|
| `learn book list [--refresh]` | your shelf, newest school year first (short names: `mathematik-verstehen-7`, `big-bang-7`; any part of the name works) |
| `learn book open <book> [page]` | the window on that page. Pages are the numbers printed in the book; `#12` is the file's 12th page. A book without printed labels learns its offset once: `learn book offset <book>` (Claude reads a page number) or `learn book offset <book> 2` |
| `learn book ask <book> <page or 72-73> "question" [--draw]` | Claude reads the page or pages (with your marks), looks up others it needs, and answers like a tutor: a hint first for tasks. "Markiere…", "circle…" or `--draw` puts its marks on the page, in digi4school too (reload the page in the browser) |
| `learn book chat <book> [clear]` | the window's conversation about a book; `clear` starts over |
| `learn book cards <book> 43-45 mathe/ableitungsregeln` | cards from book pages into a topic |
| `learn book sync [book]` | swaps your marks with digi4school (the window does this by itself): per page and kind, the side changed last wins |
| `learn book release <book> [page]` / `resume <book>` | digi4school lets only one place have a book open. *Release* (in the window: ⏏ Release) keeps the chapter you are in here and stops reaching digi4school, so the browser or the digi4school app can open it; your marks keep working and wait. *Resume* takes it back (close it in the browser first) and syncs them |
| `learn book audio <book> [track]` | a book's audio tracks (Best Shots) |
| `learn book find <book> <words> [--json]` | the pages of the book kept here (the ones you opened, or kept by Release) that have all the words; the window's *Find* (beside *Books*, *Contents*, *Pages*) marks them on the page. The book's files hold the letters only as shapes, so each page is read off its picture once (tesseract, a second or two a page, then kept) |
| `learn book add <url> [subject] [title]` | a book on another website: opens in the browser; `learn book ask` reads it there |

Pages are fetched as you open them and kept in `~/.cache/learn/books`; your marks are in
`~/doc/learn/books/<book>.json`.

**WebUntis.** Sign in once on *Planner* › *Timetable* (your school's name or town, user name, password), or with
`learn untis login`. The password is used once to get the key the Untis Mobile app uses, and is not kept; the key is encrypted with
your age key in `~/.config/learn/untis.age`. If your school signs you in through Microsoft or the like, tick *use a key* and
take it from the WebUntis website (your name › Freigaben › Zugriff über Untis Mobile › Anzeigen). Then, by itself:

- **the timetable**: the week with rooms, teachers, cancelled and changed lessons, holidays, and everything that overlaps side by side (a trip over several lessons at its full length; the lessons under it are grey and not asked for, even if the school did not cancel them); click a lesson for its details and what
  your teacher wrote down for it. Today shows the lessons of the day, or of the next school day. Holidays and cancelled lessons
  count: Today asks only about lessons that took place, as soon as they are over, with the teacher's entry filled in;
- **homework**: on the *Homework* page and Today, with a tick. What is due by the day after tomorrow is a block in the day's plan; new
  homework joins today's plan. The tick stays here, WebUntis is never changed;
- **tests**: exams in WebUntis, and lessons that are marked as a test in the timetable, are tests like those in your calendar (one that is in both shows once). A test that is moved keeps
  the topics you chose;
- **messages of the day and absences**, below the timetable.

It is fetched every half hour (6 to 22 h), with a notification for lessons that change in the next three days, new homework and new or moved tests
(`look nudges off` stops them). *subjects* says which WebUntis subject is which of yours, where the guess is wrong. What a school
hides for its students is not there (the page says so); marks are not read. *sign out* deletes the key and everything fetched.

| | What it does |
|---|---|
| `learn untis` | the next lessons, homework, tests, today's messages |
| `learn untis week [n]` | this week, or n weeks on (`1` the next, `-1` the last) |
| `learn untis sync` / `login` / `logout` | fetch it now / sign in / forget it all |
| `learn homework [done\|todo <n>]` | homework (WebUntis, eduvidual, your own); tick one off |
| `learn homework add <day> <subject> <what>` / `rm <n>` | homework only said in class (`fri`, `14.1.`, `morgen`); it joins the day's plan like the rest |
| `learn follow <subject>` / `all` | makes the topic list from what class really does (the eduvidual course, homework, lesson entries, tests, this year's school book) and marks what is taught now and what is done. `[matura]` topics and topics you have cards or work in always stay. `learn follow undo <subject>` takes it back |
| `learn prepare [subject or test]` | what the next test covers: Claude chooses its topics, files from eduvidual and pages of the school books, and says how sure it is; then cards and a practice test from them. In the window (*Planner* › the test › *prepare ›*) this is a chat: you tell Claude the Stoff or paste a picture of it (Ctrl+V: a photo of the board, a screenshot of the teacher's message), it opens files and book pages itself, and you untick things, add your own files (photos of handouts) and choose which cards to keep. `learn prepare chat [test]` is the same conversation in the terminal |

**eduvidual.** Sign in once on the *eduvidual* page (or `learn edu login`). *Sign in in the browser* works with the Bildungsportal and
everything else the website takes: at the end the browser asks to open a link with learn, say yes (if it does not ask, copy the
address that begins with `moodlemobile://` into the field that appears). With a password on eduvidual itself you can also sign in right there. Only a token is
kept, encrypted with your age key in `~/.config/learn/edu.age`. learn only reads; you hand things in on the website. Then, by itself:

- **assignments**, and quizzes and the like that have a date, are on *Homework*, on Today and in the day's plan, with the teacher's text,
  its files and, once marked, the mark and comment;
- **courses**: every course of this school year with its sections (*older courses* shows the rest) and a search over all of them. A file can be
  opened, made into `cards` (you keep the good ones) or talked about (`ask`: the tutor has read it). Claude reads PDF,
  pictures, Word and PowerPoint (old ones too), OpenDocument and pages; for those two the course needs a subject: learn guesses it, the list at the top changes it;
- **what is new** in the last week has a mark, and there is a notification for new assignments, moved dates, marks and new material (`look nudges off` stops them).

Dates are fetched every half hour (6 to 22 h), material every three hours; ↻ fetches all of it now. Files you opened are in `~/.cache/learn/edu`. *sign out* deletes the token and everything fetched.

| | What it does |
|---|---|
| `learn edu` | your courses with what is new, and homework |
| `learn edu find <words>` | material with these words in its name, text or course |
| `learn edu get <words>` | fetches that file and prints where it is: `learn cards "$(learn edu get skript ableitung)" mathe/ableitungsregeln`. `text` instead of `get`: as text, for Word and PowerPoint |
| `learn edu sync` / `login` / `logout` | fetch it now / sign in / forget it all |

**Following school:**

| | What it does |
|---|---|
| `learn class [<subject>/<topic> [now\|done\|off]]` | what class is doing now (alone: the list). Marking a topic *now* marks the subject's earlier *now* topic done |
| `learn brief [subject]` | tests, what the teacher said is needed, lessons entered, homework: what AI sessions read |
| `learn ai` | which model answered lately, and why a free one did not |
| `learn lesson <subject> ["what you did"\|photos\|file\|url\|-]` | after school: today's lesson, typed as keywords or as photos of the board and the book. Claude picks its topic, writes clean notes into the topic file (saying what it corrected), adds cards and marks the topic *now*. *Today* › `+ lesson` |
| `learn seed <subject>/<topic> [n]` | starter cards from the curriculum, for a topic you have no notes on yet (check them against class). `learn seed <subject>`: every taught topic without cards. The *seed* button on an empty topic |
| `learn vocab <englisch\|französisch\|latein>[/topic] <text\|photo\|url\|->` | vocabulary cards from a text: only words worth learning at your level, none you have already; Latin with Stammformen and genitive. *Topics* › `vocab from…` |
| `learn translate <latein\|französisch\|englisch> [focus]` | Latin: a Matura-style passage into German; French and English: six German sentences, each a grammar trap. Marked per sense unit, the errors into the error log, cards for them. *Practice* |
| `learn cram <subject>[/topic]` | the night before a test: every card of it, the least sure first, due or not (also *⋯* on a topic) |
| `learn lint [subject[/topic]] [fix]` | cards that are hard to learn for how they are written: long answers, lists, the same question twice. `fix`: Claude rewrites them (you confirm). *Stats* › card check |

New cards wait while many are due: `cap` in `learn conf` (150 reviews a day) holds back new ones
as the pile grows, so a batch of generated cards cannot bury you.

The *Write* page does blurt, Feynman and essays in the window. The *Topics* tab has these tools as
buttons on every topic (and a mixed sheet and a mock Matura per subject). The *Practice* page has the
drills; the weekly report is on *Stats* › Report.

**Progress.** Each topic has a **mastery** score: how likely you are to remember its cards today,
plus your last blurt, sheet and Feynman scores, fading over a month. `learn topics` and the
*Topics* page show it, with Matura topics marked.

`learn stats` (the *Stats* tab) shows:
- your streak (a day counts with about 10 reviews or one exercise) and XP and level;
- how often you remembered due cards;
- the reviews coming in the next week;
- time per subject this week (from the focus blocks);
- 12 weeks of activity.

**Time studied** counts by itself: while the window has the focus and you are working in Review, Practice, Write, Tutor or
Books, per subject (it stops after two minutes without a key or the mouse, five while you read a book or the tutor). Focus blocks
(`focus 25 mathe`) count too, for work on paper; the same time is never counted twice. Mastery per subject is noted once a day.

**The error log** collects every mistake with its reason: concept, memory, careless, method or
time. Blurts, sheets and drills add to it themselves; add your own with `learn err "…"`, read it with `learn errors [days]`. `hub review`
puts the week's errors and weakest topics into the weekly note. Practice sheets aim at them.

**Coding and quant:**
- `learn problem "<name or url>" ok|fail` logs a coding problem. It comes back to be solved again
  (an *explain* card: outline the approach), soon if you failed it.
- `learn dsa` shows the **Blind 75** (the classic interview list) by category: solved, tried, and the
  next problem in each category. `hub new dsa <name>` makes a practice project: `solve new two-sum`
  has Claude write the statement, a stub and tests; `solve test two-sum` runs them and, once they
  pass, logs it with `learn problem`. `solve giveup` logs a fail.
- `exercism` gives offline exercises for Python, C++, Rust….
- `learn drill math [basic|decimals|fractions|percent|80in8]` is timed mental maths; `80in8` is 80
  mixed questions in 8 minutes, like trading firms' tests (Enter skips). Your best and last scores
  are kept.
- `learn drill mm` is a **market-making game**. 8 hidden cards (1–13) and you quote bid and ask on
  their sum; a card turns each round. A trader who has seen two more cards picks off bad quotes,
  noise traders trade at random. It settles on the true sum, then shows where your quotes were off,
  with Claude's debrief if you want it.
- `learn drill prob|ev|fermi|brain` asks interview questions (probability, expected value, estimation,
  brainteasers), marked by Claude, and a missed one goes into the error log.
- `learn drill conj fr|la|en [focus]` gives conjugation and declension forms to type.

**Phone.** `learn deploy <user@server>` puts the review page on your server: a small Python server,
standard library only, run as a systemd user service. It prints a link with a key; open it on the
phone over Tailscale and add it to the home screen.
- **It works offline.** The phone loads a batch of due cards and keeps your ratings, with their
  times, until it reaches the server again (on the bus without signal).
- **Opening it offline.** For the page itself to open without a connection, serve it over HTTPS:
  `tailscale serve --bg 8765` on the server.
- **Image cards, typed answers and the confidence buttons** work there too.
- **Syncing.** `learn sync` swaps cards and reviews; `learn` and the WebUntis timer do it by
  themselves when the last one is 4 hours old. Each device writes and sends only its own log, so
  nothing collides, and a longer copy is never cut.
- **Undo.** `↶` (or `u`) takes the last grade back, also when it is already sent.
- **On this machine.** `learn serve` runs the same page here.

**Anki.** `learn export` writes `~/doc/learn/anki-export.txt`. In Anki, use File → Import; cards
imported before are updated, not doubled. Formulas come out as MathJax.

`learn help` lists every command.

**Where it shows:**
- the bar shows `cards N` while cards are due (click: review);
- the *study* widget shows cards due, streak, today's plan and tests (`widgets fields study`);
- the mode `school` opens the window;
- **reminders** (`look nudges`, on; the settings window, *day*): today's plan at 08:00, with
  the deadlines of the Matura and the ABA that are near. At 19:30,
  only if you have not studied yet, your streak and how little keeps it. On Sundays, the coach.

### Matura and ABA

The Matura at an AHS has three parts: the **ABA** (abschließende Arbeit, the paper that replaced the VWA, with a presentation), the
written exams and the oral exams. With an ABA it is 3 written and 3 oral, or 4 and 2; without one 3 + 4, 4 + 3 or 5 + 2. The rules are
in *Matura* › *How it works*, as the law stood in December 2026; your school's information counts.

**Matura** (`Ctrl+M`):

- *Choose*: click your written and oral subjects together. On the right it says whether the rules allow it (number of exams, the
  compulsory ones, the weekly hours of the oral subjects) and what it means: how many oral topics, which days. `+ plan` copies a plan to
  compare (they are shown side by side); ★ marks the one that counts. *compare them for me* has Claude propose plans from your marks, what you like and what you want to do after school.
- *Subjects*: the weekly hours (5th to 8th year added up, from your school's Stundentafel: check them), topics, how much you like each, notes.
- *Dates*: from the last day to decide against the ABA to the oral exams. "Not certain" is the ministry's draft or an estimate: *change* puts in the real day.
- *Marks*: what comes out with which mark in the 8th year and in the exam, up to *mit ausgezeichnetem Erfolg*.
- *Oral exam*: practise it. *draw two topics* takes two of the subject's Matura pool (`[matura]` in its `topics.md`; all its topics while none is marked), you choose
  one, a clock gives you 20 minutes to prepare with notes (15 for a living language), then it counts how long you speak. No AI, no grade; afterwards *Write* or the
  *Tutor* on that topic is one click away. Below: how likely one of the two topics you draw is one you know.

Deadlines of the next 40 days are on *Today* under *coming up*. The morning reminder names them 14, 7 and 3 days before, the day before and on the day.
Your plans are in `~/doc/learn/matura.json`; the year comes from `matura` in `learn conf`. In the terminal `learn matura` shows your plan, whether it is allowed, and the dates.

**ABA** (`Ctrl+L`) works in the folder of your paper: `aba` in `learn conf`, `~/doc/school/ABA` if you say nothing. It has seven tabs:

| Tab | What is on it |
|---|---|
| Overview | the steps up to the presentation with their days, and your own; from the folder's `README.md` the sections *Next steps*, *Open questions* and *Timeline*; the open boxes (`- [ ]`) of the notes at the top of the folder. *save a version* commits the whole folder in git, on this computer only: it is no backup |
| Topic | the fields of the ABA portal (the Erwartungshorizont) with their limits, saved as you write, each with *copy*, and *copy all* for your supervisor; which compulsory ones are empty or too long. *what is missing?*: Claude points at gaps, it writes nothing |
| Protocol | a line each time you worked or met your supervisor, and every use of AI with what you did yourself (tick *only those that do not say yet* to fill them in). *make the PDF* turns both into the Begleitprotokoll; *prepare the next meeting* puts together what you did since the last one, your open questions, what was unclear while reading, and what is next |
| Paper | the chapters of your LaTeX with their length; what it still lacks (the abstract's length, sources that are cited but missing, TODOs, what the portal accepts); *build the PDF*; how it grows from day to day, and what the length you agreed on asks of a week; your reading list, the PDFs in `literature/` |
| Read | the PDFs, pictures and notes of the folder (below) |
| Data | its tables (below) |
| Claude | ask about the work, a critical supervisor, feedback on a chapter, or the discussion after the presentation as practice. It asks and criticises, it does not write the paper |

**Reading** (*ABA* › *Read*):

- A PDF opens at the page where you stopped; before one is open, *Go on reading* lists those you began. *fit* (`0`) makes the page as wide as its place, again: only its text, without the margins. Drag over text, then highlight it as a *quote*, *for my argument*, *method* or *unclear* (keys `1` to `4`); each
  highlight can have a note, and the list on the right also shows those of all documents. A note is saved when you leave its field. *copy* takes all
  highlights of the list with their pages and notes as Markdown: your excerpt.
- *quote for LaTeX* copies the passage with its `\footcite`; a highlight's ⋯ also has the footnote for your own words (`cf.`, in German `vgl.`). The page is the one
  printed on it, read from the pages; *Source* puts it right where that went wrong.
- *Source*: how far you are, what you take from it, and its entry in your `.bib`: choose one, or have one drafted from the first pages and check every field. Without one, citations say `KEY`.
- *Claude*, beside the page: about what you selected, or the page you see.
- Notes (`.md`) are rendered, with tables, code, pictures and boxes. A link, or a file's name in backticks, opens that file (a table in *Data*); *contents* lists the headings;
  *edit* opens the note in the editor, and it is read again when you come back. Highlights are for PDFs only.
- The search (`Ctrl+F`) goes over all PDFs and notes: several words have to be on the same page, `"exit yield"` in quotes is exactly that. It counts the pages
  of every document and lists the first 20 of each; a document's name opens it at its first hit.
- `PgUp`/`PgDn` turn pages, `Home`/`End` go to the first and last, `Space` and the arrows scroll, `Ctrl`+wheel zooms, ☾ makes the pages dark, ☰ and ▤ hide the sides. The list of documents folds away
  when the first one opens; open it again with ☰ and it stays open from then on.

**Data** (*ABA* › *Data*) shows `.csv`, `.tsv`, `.xlsx` and the CSVs inside a `.zip`, also with tens of thousands of rows (the first time takes some seconds):

- search the rows (`Ctrl+F`); a click on a column's name sorts (again: the other way, then not at all), its edge can be pulled; a click on a cell shows the whole
  row, the arrows go on from there, `Ctrl+C` copies the cell. *only* keeps the rows with that value, *to verify* those that say `VERIFY`;
- *Row*: everything in it; where the columns are years, also as a line. *Column*: how many are filled, the mean and median, how the values are spread, the most frequent.
  The most frequent only where values come again; a column of dates says its first and last day.
  *Chart*: two columns against each other with a line through them, or the mean per group;
- *About*: what `data/README.md` says about the file (the section whose heading has its name), and what stands above the table;
- ⋯: which row has the names of the columns, if the guess is wrong. The files are never changed: *edit* opens the line of a CSV in the editor.
- German files (Statistik Austria, OeNB, German Excel: `;` between the cells, `1,5` and `1.234,5`) are read with the decimal comma; the line at the top
  then says *1,5 read as 1.5*. The list of files folds away when a table opens, as in *Read*.

**What it writes** into the folder: `aba.json` (topic, steps, protocol, highlights, reading), rows in `AI_LOG.md`, `ai-logs/` (every conversation, for the
appendix), `begleitprotokoll.md` and `.pdf`, and an entry in your `.bib` when you add one. Everything else is only read. Using AI is allowed but has to be
documented, so whatever Claude does on this page gets its line by itself; the last column, what you did yourself, is yours to fill in.

**What Claude does not get**: `interviews/` and everything `.gitignore` names (data under a licence). You can look at those files yourself, they are marked *private*.
Copies of tables and the text of PDFs, also of private ones, are in `~/.cache/learn/tables` and `~/.cache/learn/pdfs` to be quick; both can be deleted any time.

| | What it does |
|---|---|
| `learn aba` | the deadlines, what is next, how long the paper is |
| `learn aba log "<what>" [work\|meeting\|library\|other]` | a line for the protocol |
| `learn aba ai "<what for>" [tool]` | a use of AI, into `AI_LOG.md` |
| `learn aba check` | what the paper still lacks |
| `learn aba protocol` | the Begleitprotokoll as a PDF |

## Bookmarks

`bkmarker` keeps every link worth keeping. It reads each page you save, so you find it by what it says or is about, not by its
name: "track aircraft" finds Flightradar24. **The window** is `Super+Ctrl+B` (`bkmarker app [page] [words]`, or *bkmarker* in the launcher).
Its pages are `Ctrl+1` … `Ctrl+9`:

| Page | What is on it |
|---|---|
| Home | one field that searches, or saves a link you paste; what you saved last, what waits for later (or, when nothing does, what you opened lately), and a handful you saved and never opened (others every day); your categories and the twelve most used tags |
| Links | categories on the left, the list, and the link you picked on the right: open, favourite, later, category (with a guess when enough of the links most like it agree), tags, notes (saved by themselves), what it is, the saved text, *more like this*. *find more* looks for similar ones on GitHub or the web. Drag a link onto a category to file it. **Several at once**: `Ctrl`+click, `Shift`+click or `Shift`+`↑` `↓`, `Ctrl+A` for all that are shown; then file, tag, mark, open, copy or throw them away together. A search shows under each link the place in your note or the page that has the words, and says *Nothing fits* when no word is there and nothing is close in meaning. The tags of the link are buttons: a click lists the links with it (`tag:x`) |
| Videos | YouTube links with their pictures; what is said in them is found, too |
| Read later | what you put there with the button *later* or the key `l` |
| Ask | ask in your own words ("what do I have for…"): Claude answers from your links and names them |
| Discover | Claude searches the web for pages you do not have yet; *save* keeps one |
| Add | paste any text with links in it; import from a browser on this machine, a file (a browser's export, a copy from here, any text) or GitHub stars; export as HTML (for a browser) or JSON (a copy) into `~/dl` |
| Sort | links without a category or without tags. Those without a category get a proposal when enough links like them agree on one; *let Claude propose* does up to 40 at once, and nothing changes until you accept. Rename or join categories and tags |
| Upkeep | pages that are gone (*check every link now*; each has its archived copy), that could not be read (*read their archived copies* gets the text from the Wayback Machine, so the search knows it: slowly, one after the other), that are saved twice (*join*; links with only the same title on one site are listed apart, as a guess, and are joined one by one), and the trash, which keeps a deleted link for 30 days |

Keys on Links, Videos and Read later: `/` search, `↑` `↓` (or `j` `k`), `Enter` open, `s` favourite, `l` later, `c` category, `t` tags, `n` notes,
`Ctrl+C` copy the address, `Delete`. `Ctrl+Z` takes back the last changes: the trash, categories, tags, marks, renaming, joining; what you wrote since stays (also the title, tags and notes you typed). On every page: `Ctrl+F` search, `Ctrl+V` save the links in the clipboard
(`Ctrl+Shift+V` while you are in a field), or drop a link or a file on the window; `Escape` leaves a field, then clears the search, then closes the window. Filters in the
search: `cat:chess`, `tag:nix`, `site:github.com`, `is:star`, `is:later`, `is:unread`, `is:dead`, `is:failed`.

In a terminal: `bkmarker <words>`, `bkmarker open <number>`, `bkmarker add`, `bkmarker ask <question>`, `bkmarker import`, `bkmarker export`,
`bkmarker status`; `bkmarker help` has them all.

- **What goes where.** Saving a link asks its site for the page and its icon. The search runs on this machine (a small model, 84 MB, downloaded
  once). *Read their archived copies* asks archive.org for the
  addresses. Only *Ask*, *ask Claude*, *let Claude propose* and *Discover* send something to Claude. The first three: the links in question,
  with a part of their text. *Discover*: what you look for, and the addresses of up to 40 links of yours close to it, so that it leaves them out; it searches the web.
- Addresses at home (`localhost:8096`, `192.168.…`, `nas.local`) can be saved too. They are never sent to archive.org, and one that does not
  answer is not called gone: you may only be elsewhere.
- GitHub allows 60 questions an hour; after `gh auth login` it is 5000, and *GitHub stars* can import your own without a name.
- Everything is in `~/.local/share/bkmarker`. The snapshots of `/home` have it; a copy on another disk or machine only once a backup
  is on (`backupExternal`, `backupHomelab`, `backupCloud`, see *Safety*), or when you export one (*Add*, *a copy (JSON)*).

## Calculator

`nspire` (feature `nspire`) does for a TI-Nspire CX II what TI's own programs, which do not run on Linux, do elsewhere. **The window** is *hub Nspire* in
the launcher (`nspire app [page]`); plug the calculator in with a USB data cable and it notices by itself.

| Page | What is on it |
|---|---|
| Calculator | OS version, free space, and *Back up everything* (`nspire backup`): every file in a new folder in `~/doc/nspire/backup` |
| Files | upload (also by dropping files on the window), download, rename, delete, new folder. Nothing is overwritten or deleted without asking. In a terminal `nspire ls`, `get`, `put`, `mv`, `cp`, `rm`, `mkdir` |
| Screenshots | the calculator's screen as a PNG in `~/doc/nspire/screenshots` (`nspire shot`) |
| Scripts | `.py` files (several make one document) or a `.lua` file as a `.tns` document, and send it (`nspire make a.py --send`) |
| Tools | leave Press-to-Test, install an OS, start the emulator |

- **Leaving Press-to-Test** (`nspire exit-test`) sends TI's document "Exit Test Mode". The calculator restarts and what was made in the mode is deleted. It has
  not been tried on a real calculator: do not count on it before an exam. A second calculator with a cable always works.
- **An OS** (`nspire os <file>`) is installed only after you confirmed the charge and typed the version. You get the file from TI's page (a button opens it) and put it
  into `~/doc/nspire/os`. Nothing is ever suggested or downloaded. An older version is usually refused, so an update cannot be undone. This, too, has never been tried on a real calculator.
- **The emulator** Firebird needs boot files read out of your own calculator with Ndless, which runs on OS 6.2.0.333 and 6.4.0.74, not on 6.3.
  For a CX II that alone is not enough: it also takes decryption keys (hackspire.org, *Emulators*).
  Click on the calculator's screen and it clicks there, about half a second later; hold the button to only bring the pointer to the mouse.
  Menus have no pointer on this calculator, so a click does nothing there: press the entry's number, or the pad's edges and its middle.
  What you put on it is gone when Firebird closes, unless you save it: *Flash* › *Save*.
  The pad at the top of the Keypad panel is the touchpad: its middle selects, its edges are the arrows, dragging moves the pointer.
- **Ndless** runs programs written in C on the calculator, from the internet or your own. It has to be running: after every restart open
  `ndless/ndless_installer_4.5.5-6.2.0-6.4.0` on the calculator again. *Programs from the internet*: unzip, read the readme, upload the `.tns` files
  (*Files*, or `nspire put`), open them on the calculator. It has to say CX II, or be new enough: old ones may only show a wrong picture or crash. A crash restarts the
  calculator, so save first and have a backup. *Your own*: `hub new ndless <name>` makes a project with the Ndless project's SDK (C++, C, SDL, freetype, zlib, gdb) and an example in C++ (`main.cpp`)
  that fills the screen until `esc`; `make` builds `<name>.tns`, `make emu` also puts it into the running Firebird (folder `/programs`, which must exist there; leave a running program first), where *Open* starts it (nothing arrives: `F10` in Firebird, then again),
  `make send` puts it on the real calculator (`make send TO=/games`). Every `.c`, `.cpp` and `.S` file in the project is compiled.
- Not possible here: opening or editing `.tns` documents, the apps of TI's Student Software, sensors, more than one calculator at a time.

## Documents

- `hub new typst` picks one of your Typst templates (every folder in `~/tpl/typst` is one; this repo's paper, protokoll, handout and aba are copied there once each, and one you delete stays gone) and creates the document in the folder you are in, with the title, your name, school and class filled in. Typst is a newer LaTeX: readable markup, compiles in milliseconds. In nvim `\ll` rebuilds the PDF as you type and shows it in zathura (a chapter file compiles the `main.typ` above it); outside it, `typst watch main.typ`; `main.typ` explains itself at the top. Sources go into `refs.bib`, cited as `@key[S. 12]`.
- `hub new tex` picks one of your templates (every folder in `~/tpl/latex` is one) and creates the document in the folder you are in.
- `fig <name>` draws a figure in Inkscape and puts the `\includegraphics` line in the clipboard.
- `hub untex <file.pdf>` turns a PDF or scan back into LaTeX source. The first run downloads several GB of models.

## Money

- `hub vault open|close|status`: the separately encrypted directory `~/vlt`. `~/fin` points into it. It closes on lock and suspend. While it is open the bar shows **vlt** (`look vault`); a click closes it. The passphrase comes from KeePassXC only when its database is already unlocked (an entry with the attribute `hub=vault`); otherwise `vault open` asks for it in the terminal and leaves KeePassXC alone.
- `hub fava` opens the vault and the accounting dashboard (ledger in `~/fin/ledger`).
- `hub mkt` prints quotes for `config/market/watchlist` (`hub mkt watch add|rm <symbol>` changes it), with the markets widget's columns (`mkt cols` = `widgets fields markets`); `hub mkt hist <symbol>` stores daily history as parquet in `~/dat/mkt`.
- `hub new quant <name>` creates a research project (polars, duckdb, numba, jupyter).

## Battery and performance

`hub energy` (menu `energy`; without `look compact`, click the battery in the bar) shows the charge, the draw, the time left
(or to full), the battery's health, the processes using the most CPU (measured
over 3 seconds) and RAM, and what could be saved right now. The time left is measured: the energy the
battery really lost over the last 15 minutes (one sample a minute, feature `power`), so it settles a
few minutes after unplugging; before that it uses the momentary draw.
`energy health` shows the battery's capacity month by month (a sample a day, kept for good) and how much it lost since
the first month; `hub energy` names the trend under *Health*.

| Command | What it does |
|---|---|
| `energy saver` | Power-saver profile, screen at 30%, bluetooth off when nothing is connected, idle Docker, ollama and libvirt stopped |
| `energy balanced` | The default; undoes everything saver did |
| `energy performance` | Full speed for builds and games; also undoes saver |
| `energy top` | The process list, refreshed every 5 seconds (right-click the battery) |

`mode battery` is `energy saver` until you leave the mode. The profile never changes by itself: within a minute
of unplugging a notification offers the power saver, and on the charger balanced again (`look plug off`: no offer).

## Safety

- `/home` is snapshotted automatically. **Restore a file** (`hub restore`, menu *restore*, or the
  settings window, *updates*): pick a file (deleted ones too), then a version by date; it is put
  back and what was there is kept as `<file>.before-restore`. `restore <file>` skips the first
  step. The snapshots themselves are under `/home/.snapshots/<n>/snapshot/`.
- `hub bak` runs every enabled backup now. Backups are off until you switch on `backupExternal`,
  `backupHomelab` or `backupCloud`. The cloud target reads its repository and credentials from the
  secrets `restic-cloud-repo` and `restic-cloud-env` (see `modules/backup.nix`).
- The disk checks itself: a monthly btrfs scrub reads every block back against its checksum, and
  smartd watches the SSD. Errors from either show in `hub health` and the bar; smartd also notifies.
- `hub restore-test` takes a random file from the newest snapshot, restores it from each backup that can be reached and compares it with the snapshot copy. It runs by itself once a month (a timer from `modules/backup.nix`); `hub health` and the bar say so when the last run failed or none happened for 45 days.
- `hub sec` edits the encrypted secrets.
- **Fresh root** (feature `freshRoot`, off by default): `/` becomes a RAM disk that starts empty at
  every boot, so nothing undeclared piles up. `/home`, `/nix`, logs and the directories listed in
  `modules/fresh-root.nix` (service state, VPN account, host keys) survive. Before switching it on,
  run `hub passwd` and use that instead of `passwd` from then on, or the password resets to the
  initial one at reboot. It takes effect at the next reboot; switching it off and rebooting brings
  the ordinary root back with its state.
- `hub disk` shows what is using your home; `hub firmware` installs firmware updates.

## Lab and homelab

- `hub lab up|down|reset <name>`, `hub lab list`: disposable VMs from base images in `~/tec/vm/<name>.qcow2`,
  on an isolated network that cannot reach the LAN. `reset` returns one to its base state.
- `hub probe` shows which homelab services are up. List them in `config/homelab/services`
  (a name and a URL per line). One that is down shows in the bar's health indicator and in the
  `services` widget.
- `hub ssh` (or `hp`, `Super+Ctrl+S`) picks one of your machines (the tailnet, and every host in
  `~/.ssh/config`), the last used first, and opens SSH with a resumed tmux session: you find the
  session as you left it. In a terminal it shows each machine's details (where it really goes,
  its key, whether it answers); there Enter connects, Ctrl-S opens a plain shell, Ctrl-O opens its
  files, Ctrl-W wakes it, Ctrl-Y copies the command, Ctrl-K puts your key on it, Ctrl-A adds a
  machine, Ctrl-E edits the SSH config.
  `hub ssh <host>` goes straight there, `hub ssh <host> <command>` runs one command;
  `hub ssh add <name> <user@address> [port]` adds a machine, `hub ssh key <host>` sends your key
  (no password from then on), `hub ssh info <host>`. Files: `hub ssh send <file>... <host>[:<dir>]`
  copies there (with progress; resumable), `hub ssh get <host>:<path> [<dir>]` copies here (to
  `~/dl`), `hub ssh files <host> [<path>]` shows its files in the file manager (`hub ssh files
  <host> off` lets go). `hub ssh wake <host>` wakes a machine that sleeps or is off (wake-on-LAN,
  on in its BIOS; same network only): its network card address is learned while it is up on your
  network, or give it once: `hub ssh wake <host> aa:bb:cc:dd:ee:ff`. `hub ssh status`: every
  machine up or down (also the *hosts* widget). Tailnet machines stay in the list while
  Tailscale is off; going to one (or to any Tailscale address) asks "Turn it on? [y/n]" first,
  and `y` turns Tailscale on (no password needed: you are its operator). In kitty it connects with `kitten ssh`, so
  the far side knows the terminal (colours, keys work), and sessions to one host share a connection.
- `hub deploy <host>` rebuilds a remote host from here; `hub install <host> <ip>` installs one. `hub iso` (or `bin/build-iso` on a machine without NixOS) builds the installer into `iso/`, `hub flash` writes it to a USB stick; on boot it starts `hub-install`, a menu-driven installer (whole disk, free space or one partition next to Windows; see docs/INSTALL.md). `hub test-install [whole|dual|replace|tui|fresh|desk]` installs a test host with it in a VM (~10 min; `dual` into free space next to a fake Windows, `replace` over one of its partitions, `tui` through the menus by keystroke, `fresh` with the freshRoot feature, `desk` a full desktop in two stages). `hub test-tools` boots dev-hub in a VM and runs `hub selftest` in it. `hub test-configs` evaluates every configuration the installer can write (each feature alone, all of them with every app, dual boot, other keyboards and time zones) and every host.
- `hub net` shows wifi, address, VPN and tailnet state.
- Wifi connected but nothing loads: `wifiwatch now` shows whether the router, the internet and DNS answer and whether packets still leave; `wifiwatch` lists the stalls the watcher logged (feature `wifiwatch`).
- `hub ai` opens OpenCode in the current folder with a coding model that runs on this machine (nothing leaves it). The first
  time it downloads the model (about 22 GB). `hub ai stop` frees the memory (about 14 GB); `hub ai list`, `up`,
  `get`, `log` do the rest. Another model: add an entry in `config/ai/models.json` (name, Hugging Face `repo` and GGUF
  `file`, context, llama-server's `args`), then `hub ai <its name>`; no rebuild. OpenCode itself is an app: `hub apps on opencode`.
  The model can ask Claude for help: say "ask Claude why …" (`claude_ask`, reads the project) or "let Claude do …" (`claude_do`,
  also edits its files, no commands). OpenCode asks you before each call; Claude then sees files of the project, and it counts towards your Claude limits.
- `ask <question>` queries the local model (feature `ai`); it reads stdin too: `git diff | ask "review this"`.

## Home directory

| Folder | Contents |
|---|---|
| `doc` | `personal`, `work`, `school`, `notes` |
| `dev` | `active`, `work`, `finished`, `practice`, `testing` |
| `dl` | Downloads |
| `tpl` | Templates (`latex`, `typst`) |
| `med` | `img/shot`, `img/wall`, `vid/rec` |
| `ent` | `games` |
| `hkng` | Security work |
| `dat` | `bak`, `arc`, `mkt` |
| `tec` | `nix` (this repo), `vm`, `lab`, `sftw` |
| `fin` → `vlt/fin` | Finance, inside the vault |

`ls` (lsd) gives each of these folders its own icon: `config/lsd/icons.yaml`, live (no rebuild once linked).

## Screen time

**Screen Time** in the app launcher (`Super+Space`) opens it, as does the *Time* page of `Super+Ctrl+T`.

`day watch` looks every 5 seconds and adds up, per day (05:00 to 05:00):

- **apps** in front, and **programs**: a terminal counts as what runs in it (nvim, claude), through tmux
- **websites** in front (Zen and Firefox), by domain
- **running**: how long a program had a window or ran in a terminal, looked at or not
- **played** and **played in the background**: music and video, also while you did something else or were away
- app changes, the longest stay, and the hours of the day

Each app, program and website has its icon beside it: an app's from its launcher entry, a website's
the one bkmarker keeps for its domain (`bkmarker icons <domain>…` fetches the ones it has not seen
yet, once, in the background; offline it waits); otherwise its first letter.

Away (3 minutes without input) or locked counts nothing as in front, except a video you are watching.
It stays on this machine (`~/.local/share/hub/screen`): names of apps and domains, never titles or
addresses. Websites come from the browser's saved tabs, so a page is known after up to 15 seconds, and
private windows count as "other pages". `look track off` stops all counting.
