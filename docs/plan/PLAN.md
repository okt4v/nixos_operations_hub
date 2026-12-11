# Plan: what to fix, change and add in the hub's own apps

From the audit of 8 December 2026 (commit a0a8ca5). Every app was opened and used in a sandbox
with a copy of the real data, every engine was read, the existing checks were run first: `hub check`,
`hub selftest`, `hub test-apps`, `hub test-computer` and the `day`, `bkmarker`, `learn` self tests
**all pass**. So everything below is what they do not see.

## How to work through it

- One package below = one sitting and one or a few commits. Order matters: earlier ones are worse or make later ones easier.
- An ID (`L4`) is an entry in [findings/](findings/) with the place, the proof and the fix in detail.
  Read that entry before starting; line numbers are those of commit a0a8ca5.
  `D` [day](findings/day.md) · `B E U F` [bkmarker, seek](findings/bkmarker.md) · `L` [learn engine](findings/learn-engine.md) ·
  `S` [learn: study pages](findings/learn-study.md) · `M` [learn: books, reader, tables, ABA, Matura](findings/learn-material.md) ·
  `W` [settings, widgets, bar, panel](findings/desktop.md) · `C` [tools, keys, docs](findings/tools.md)
- **✔** = the cause was read a second time in the code after the report. The others: their entry says REPRODUCED, MEASURED or CODE
  (CODE = only read; reproduce it before fixing).
- `bin/sandbox` (moved from docs/plan/sandbox; `hub sandbox`) runs the apps on a headless screen with a copy of the home and the repo, with real clicks and keys
  (its header explains it; `sandbox base` again after a change). It copies no logins; keep it that way: an open book syncs with digi4school by itself.
- For each bug fix add the case to the self test of its app. Tick the box here in the same commit. GUIDE, CLAUDE.md and the skill as always.
- Sizes: S under an hour, M a few hours, L a day.

## Decide first (the recommendation is what the packages assume)

1. **Escape.** Today it closes any window at once, with what was typed. Recommended: it leaves the field or form, then the sub page, and closes only a window where nothing is in progress.
2. **One look for five apps.** settings/widgets/day have orange capital headings and tabs; learn/bkmarker a sidebar, tiles and soft panels. Recommended: the learn/bkmarker look for day too; settings and widgets keep their tabs but share headings, panels and radius.
3. **Bar on three screens.** Recommended: everything on one screen, the others only workspaces and the clock. (Alternative: the same bar everywhere, scripts sharing one result.)
4. **`hub drill`** (backup restore test) has the same name as `learn drill`. Recommended: rename it to `hub restore-test`.

---

## Package 1: wrong results and lost work (do now)

- [x] **M1** ✔ The PDF reader always opens at page 1 and overwrites the saved page. S
- [x] **D1** ✔ Changing or deleting the running session jams the runner: stop and start fail, and no reminder or nudge comes any more. S
- [x] **D9** ✔ `day watch` ends for good after one slow answer from sway (or when swayidle dies). Retry, and let `hub health` say when it is not running. S
- [x] **L4** ✔ Ticking homework in today's plan does not tick the homework and writes junk keys into planner.json. Also clean up existing one-character keys. S
- [x] **L5** One AI answer with `"score": "85"` as text breaks `learn`, the dashboard and the bar for good. S
- [x] **L18 = S2** ✔, **S3** A Claude error ("not logged in", limit reached) is taken as the tutor's answer, counted as studying and, for the ABA, written into the AI log that is handed in. And the typed question is gone. S
- [x] **L21** ✔ A stroke drawn in a book while it syncs is deleted. S
- [x] **L25** ✔ German CSV files: `1,381` is read as 1381. Matters for the data of the ABA: check tables already used. S
- [x] **L16** ✔, **L17** Text written in the terminal (essay, blurt, translation) is lost when Claude fails; the essay's task never reaches Claude. S
- [x] **S1** Review says "Nothing due ✓" and finishes the block when `learn` in fact crashed. `json_async` should hand on the error. S
- [x] **C1** ✔ Escape in the clipboard picker empties the clipboard; a cancelled screenshot or `grab` the same way. S
- [x] **C3, C4** `triage` aborts on a line without a time, cuts words off, and overwrites what `cap` adds meanwhile. S
- [x] **C6** `minutes` fetches its model only after the meeting; if that fails the next run overwrites the recording. M
- [x] **D16** One click on a reminder in Plan deletes it, a daily one for good. S

## Package 2: cards, before the waiting drafts are accepted

There are no cards yet, only drafts. Changes to how a card is read and named need no migration **now**; later they do.

- [x] **L6** ✔ "1. Weltkrieg" and "2. Weltkrieg" become the same card and one vanishes. S
- [x] **L8** A leading minus is eaten (`-5 °C`). **L7** Gaps with braces inside formulas are cut. **L9** Image cards fail with a space in the file name. **L29** `Q:/A:` pairs without a blank line, doubles dropped silently. S each
- [x] **S5** "You have it" never shows when you come to the drafts from Today, so doubles are kept. Do the check in the engine. S
- [x] **L10** A card is due only at the hour of its last review: afternoon study after an evening session shows almost nothing. S
- [x] **L11** Cards graded "again" at the end never come back in the window. S
- [x] **L12** ✔ FSRS-5 without its damping of difficulty: hard cards stay on tiny intervals. S
- [x] **L26** Vectors, matrices and n-th roots are unreadable (most of the 7th year). S
- [x] **L19** Answers of Claude in an unexpected shape end in a traceback, half saved. M
- [x] **L36** Self test cases for all of package 1 and 2. S

## Package 3: the bar and the battery

Measured on the real machine with three screens: **the bar's scripts use 22 s of CPU per minute, over a third of a core, all day.** waybar runs every module once per screen, so `rec bar` (every second, almost always empty) starts three times a second, about 48 ms each: 8 to 9 s per minute alone. (W10's own numbers are for one screen.)

- [x] **W8** ✔ `custom/rec` only on its signal; while recording, `rec` itself sends it every second. S. Removes about 40 %.
- [x] Decision 3: one full bar, a small one on the other screens. M. Removes about two thirds of the rest.
- [x] **W10, C13** `quick status` (about 210 ms): no `powerprofilesctl` (a Python start), one `bluetoothctl`, otherwise on signals and every 60 s. `hp --bar` asks tailscale twice. **L32** `draftsbar` with jq instead of the whole engine (115 to 180 ms against 6). M *C13 partly: no systemd timer for `health`, no touchpad subscription.*
- [x] **C8** A `timeout` before every outside call of a bar script; names from the air through `jq`, not `printf`. S
- [x] **W12** The side panel opens after 1 s because it first builds its state: open first, fill then; `quick json` every 5 s costs 13 % of a core while it is open (khal again). S
- [x] Measure again the same way (CPU of waybar's children over 60 s, from `/proc/<pid>/stat`). Goal: under 3 s per minute. *Done: 12.5 s → 1.35 s per minute with three screens.*

## Package 4: one kit under the five apps

What every app needs once. Do it before the layout work.

- [x] **W1** The dots of ä ö ü nearly vanish in Share Tech Mono: the font's hinting rounds them away at 10 pt. `hinting=false` for the chosen fonts in the fontconfig file `theme` writes; check on the real screens, GTK also reads `font-hinting` (now `slight`) from gsettings. S, and the most visible fix of all.
- [x] **D24, S7** Escape (decision 1) in `hubgtk.close_on_escape`, then used by all; a running mock interview is kept in a file. M
- [x] **S4, M14, W14, D14, U2** Windows that fit: learn needs at least about 1250x809, day about 900. Default size from the screen, stacks not homogeneous, sidebars that scroll or shrink to icons. M *U2 partly: bkmarker's detail pane still takes about 435 px at 900 (its button row would have to wrap).*
- [x] **W3** Open windows follow a theme or font change (one watcher in `hubgtk`, and each app's own CSS registered with it). M
- [x] **W13** Shared pieces (tile, pill, section, sidebar, panel colours, `run_async`) move from learnkit/bkmarkerkit into `hubgtk`; `look corners` then counts everywhere. L (decision 2)
- [x] **D19, W15, S21** The same keys everywhere: Ctrl+1… pages, Ctrl+F or `/` the search, focus in the page's main field after switching. S each
- [x] **W5** GTK's own spin buttons are red and green by accident. **W2** A long message widens the window. S
- [x] **W7** Dim text is too faint in tokyo-night, solarized, rose-pine, nord, gruvbox; new values are in the entry. S

## Package 5: nothing freezes

- [x] **L30** Each log is read up to 41 times per command: keep it per run. Nearly halves dashboard and stats. S
- [x] **L31** khal costs about 0.4 s in every dashboard, planner, widget and Day page: cache it while the calendar folder is unchanged; **D12** the Plan page calls it seven times, and Now refreshes fully every minute, even hidden. S
- [x] **S12, L33, S6** With a year of cards each card would take 0.5 to 0.9 s, and keys pressed meanwhile are lost: `rate --next` in one process, the next card fetched ahead, one key remembered. M *Not done: the card after next fetched ahead (S12c), and a replay cache kept on disk (S12a); `rate --next` plus the remembered key were enough.*
- [x] **S13, M9** No `learn` on the window's main thread (0.2 to 1.4 s freezes). **S14** Today polls every 15 s. M
- [x] **M5** Every pen stroke blocks 0.15 s, the eraser once per stroke: one background writer, one undo step. **M6** The eraser misses the sides of boxes. M
- [x] **M2** ✔ Fast page turns in Books collide on one temp file. **M8** Both pages of a spread at once (now about 3.6 s). M
- [x] **W4, W9** Every click in the widgets app freezes it for about 1 s: about 60 forks in `widgets`, and a stalled eww freezes it altogether. M
- [x] **W11** `settings json` takes 1 s of CPU after every click: only the open tab. M
- [x] **E1** bkmarker's Sort page works out suggestions for all rows on each reload (about 0.65 s for 100). **E2, E3, M10, S15** caches and lists that grow. S each
- [x] **L20** Two changes to today's plan at once lose one; an empty plan file stops everything until the next day. S

## Package 6: day, made pleasant

- [x] **D2, D3, D10** The quick line: `remind 5h tea` means in five hours; `day session start mathe 25` works; "so", "do", "mi" stay in the text. S
- [x] **D8** It says what it understood ("mathe on Friday, 16:00, 45 min"). S
- [x] **D5, D6, D11** Weekly series: changes do not rewrite past weeks; "only this one" or "from here on"; a moved session keeps its state. M
- [x] **D7** Done or skipped can be taken back. **D18** The "how did it go" question can be waved away. S
- [x] Layout of Now (**D13, D20, D15**): "plan my day" once; the circles next to their text, and tickable; tomorrow and open tasks in the empty lower part; the launcher row small; "late" says what it means, missed sessions offer "tomorrow". M
- [x] Layout of Plan (**D17**): all-day events as a thin line on top, not repeated like appointments; calendar, lessons and sessions in different colours; the topic on a second line. M
- [x] **D21** Evening shows the day's sessions and habits. **D22** Wind-down follows tomorrow's lessons. **D23** Web time by domain instead of "other". M each
- [x] **D4** A session started after midnight is kept at 05:xx. S

## Package 7: learn, pages and plan

- [x] **L24** A full day drops steps for tomorrow's test but keeps homework for the day after. S
- [x] **L13, L14** Calendar tests get the wrong subject from single letters; topics below the first line are not read. S
- [x] **L23** Knowledge from exercises does not fade, then after 90 days counts as never touched. S
- [x] **S8** Tests can be changed and removed; the same one is not added twice. M
- [x] **M12** Reader, tables and books: side lists fold away when something is open (now a page is 340 px wide). M
- [x] **M3, M4** The reader's search stops at 200 hits inside the first document, and cuts its results off. S
- [x] **S18** Today: homework once, plan and tests without scrolling. **S16** The question does not jump when the answer appears. M
- [x] **S17** Ctrl+K also finds actions (next block, add card, add test, drafts). S
- [x] **M16** Cached courses stay readable without a login. **M13** No dead controls on empty pages. S
- [x] Small: **S9, S10, S11, S19, S22, M7, M11, M15, L22, L27, L28**. S each *S22 could not be reproduced (perhaps only with classic scrollbars).*
- [x] New: **M17** search in a school book (M); **S20** tutor talks survive closing (M)

## Package 8: bkmarker and seek

- [x] **B2** ✔ Ctrl+Z ignores typed titles, tags and notes, or undoes something else instead. S
- [x] **B1, U1** The video grid: arrow keys skip videos, one wide card per row. One fix: real columns. S
- [x] **B3** `bkmarker app nix flakes` loses the search. S
- [x] **B4** "Join them all" only for the same address, not for the same title. S
- [x] **B5, B6** Nonsense finds 13 links, `c++` finds 200. **B7** Export everything that was written. S/M
- [x] **E4** `seek --inside` shows nothing for 3.6 s the first time; its cache only grows. S
- [x] **U3, U4** Sort and Ask pages. **F1** seek finds links by category and tag. **F2** Tags as buttons. S/M

## Package 9: tools, keys, dashboard

- [x] **C9** The key list and the docs describe many keys wrongly: a description at the end of each binding, checked by `hub check`. M
- [x] **C7** A focus block survives a suspend, sites stay blocked: a wall-clock timer. Reproduce with a suspend first. S
- [x] **C5, C17** The restore test picks files that are never backed up; then run it monthly and let `health` report it. M
- [x] **C2** "Weakest topics" in the weekly review are just the first five. S
- [x] **W6, W16** Widgets overlap on smaller screens; long lines get a limit, the widgets app warns. M *W6 partly: no maximum width for a place's window, no row cap for markets.*
- [x] Small: **C10, C11, C12, C14, C15, C16, C18**. S each *Not done: C18 (`hub remind` stays, `card` does not escape ` :: `); C16 partly (`triage` is no menu section).*

## Package 10: the phone page, before the first `learn deploy`

No server is set up, so nothing is lost today. **Do not deploy before the first three.**

- [x] **L1** ✔ The second sync overwrites what was reviewed on the phone. S
- [x] **L2** ✔ A file is missing from the copy: the page never starts. S
- [x] **L3** Fast answers are sent twice or lost. S
- [x] **L15** The daily sync hardly ever runs. **L34** undo, **L35** pictures offline. S each

## Package 11: tests that would have seen this

- [x] `docs/plan/sandbox` becomes `bin/sandbox` (recipe, selftest line, GUIDE), and `hub test-apps` gains a second run on it: every page of every app with real data, failing on a traceback or a new `Gtk-CRITICAL`. It now sees only the first page of an empty home. M
- [x] Functional tests for `triage`, `cap`, `restore`, `review`; shellcheck also for `config/mode/*.sh`; more programs in `selftest` (list in tools.md, "Checked and fine"). M

## Not looked at

Real answers of Claude and the free models; live WebUntis, eduvidual and digi4school; pen and eraser by hand; notification buttons;
the calendar popup, wifi/bluetooth lists, on-screen levels and the overview; recording and dictation; suspend; `flash`, `lab`, the installer and its VM tests;
the Matura dates and rules against the law; the palettes by eye (their contrast was calculated). After packages 1 to 4, half an hour with `computer` on the real screen is worth it for these.
