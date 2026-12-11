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

- [ ] **M1** ✔ The PDF reader always opens at page 1 and overwrites the saved page. S
- [ ] **D1** ✔ Changing or deleting the running session jams the runner: stop and start fail, and no reminder or nudge comes any more. S
- [ ] **D9** ✔ `day watch` ends for good after one slow answer from sway (or when swayidle dies). Retry, and let `hub health` say when it is not running. S
- [ ] **L4** ✔ Ticking homework in today's plan does not tick the homework and writes junk keys into planner.json. Also clean up existing one-character keys. S
- [ ] **L5** One AI answer with `"score": "85"` as text breaks `learn`, the dashboard and the bar for good. S
- [ ] **L18 = S2** ✔, **S3** A Claude error ("not logged in", limit reached) is taken as the tutor's answer, counted as studying and, for the ABA, written into the AI log that is handed in. And the typed question is gone. S
- [ ] **L21** ✔ A stroke drawn in a book while it syncs is deleted. S
- [ ] **L25** ✔ German CSV files: `1,381` is read as 1381. Matters for the data of the ABA: check tables already used. S
- [ ] **L16** ✔, **L17** Text written in the terminal (essay, blurt, translation) is lost when Claude fails; the essay's task never reaches Claude. S
- [ ] **S1** Review says "Nothing due ✓" and finishes the block when `learn` in fact crashed. `json_async` should hand on the error. S
- [ ] **C1** ✔ Escape in the clipboard picker empties the clipboard; a cancelled screenshot or `grab` the same way. S
- [ ] **C3, C4** `triage` aborts on a line without a time, cuts words off, and overwrites what `cap` adds meanwhile. S
- [ ] **C6** `minutes` fetches its model only after the meeting; if that fails the next run overwrites the recording. M
- [ ] **D16** One click on a reminder in Plan deletes it, a daily one for good. S

## Package 2: cards, before the waiting drafts are accepted

There are no cards yet, only drafts. Changes to how a card is read and named need no migration **now**; later they do.

- [ ] **L6** ✔ "1. Weltkrieg" and "2. Weltkrieg" become the same card and one vanishes. S
- [ ] **L8** A leading minus is eaten (`-5 °C`). **L7** Gaps with braces inside formulas are cut. **L9** Image cards fail with a space in the file name. **L29** `Q:/A:` pairs without a blank line, doubles dropped silently. S each
- [ ] **S5** "You have it" never shows when you come to the drafts from Today, so doubles are kept. Do the check in the engine. S
- [ ] **L10** A card is due only at the hour of its last review: afternoon study after an evening session shows almost nothing. S
- [ ] **L11** Cards graded "again" at the end never come back in the window. S
- [ ] **L12** ✔ FSRS-5 without its damping of difficulty: hard cards stay on tiny intervals. S
- [ ] **L26** Vectors, matrices and n-th roots are unreadable (most of the 7th year). S
- [ ] **L19** Answers of Claude in an unexpected shape end in a traceback, half saved. M
- [ ] **L36** Self test cases for all of package 1 and 2. S

## Package 3: the bar and the battery

Measured on the real machine with three screens: **the bar's scripts use 22 s of CPU per minute, over a third of a core, all day.** waybar runs every module once per screen, so `rec bar` (every second, almost always empty) starts three times a second, about 48 ms each: 8 to 9 s per minute alone. (W10's own numbers are for one screen.)

- [ ] **W8** ✔ `custom/rec` only on its signal; while recording, `rec` itself sends it every second. S. Removes about 40 %.
- [ ] Decision 3: one full bar, a small one on the other screens. M. Removes about two thirds of the rest.
- [ ] **W10, C13** `quick status` (about 210 ms): no `powerprofilesctl` (a Python start), one `bluetoothctl`, otherwise on signals and every 60 s. `hp --bar` asks tailscale twice. **L32** `draftsbar` with jq instead of the whole engine (115 to 180 ms against 6). M
- [ ] **C8** A `timeout` before every outside call of a bar script; names from the air through `jq`, not `printf`. S
- [ ] **W12** The side panel opens after 1 s because it first builds its state: open first, fill then; `quick json` every 5 s costs 13 % of a core while it is open (khal again). S
- [ ] Measure again the same way (CPU of waybar's children over 60 s, from `/proc/<pid>/stat`). Goal: under 3 s per minute.

## Package 4: one kit under the five apps

What every app needs once. Do it before the layout work.

- [ ] **W1** The dots of ä ö ü nearly vanish in Share Tech Mono: the font's hinting rounds them away at 10 pt. `hinting=false` for the chosen fonts in the fontconfig file `theme` writes; check on the real screens, GTK also reads `font-hinting` (now `slight`) from gsettings. S, and the most visible fix of all.
- [ ] **D24, S7** Escape (decision 1) in `hubgtk.close_on_escape`, then used by all; a running mock interview is kept in a file. M
- [ ] **S4, M14, W14, D14, U2** Windows that fit: learn needs at least about 1250x809, day about 900. Default size from the screen, stacks not homogeneous, sidebars that scroll or shrink to icons. M
- [ ] **W3** Open windows follow a theme or font change (one watcher in `hubgtk`, and each app's own CSS registered with it). M
- [ ] **W13** Shared pieces (tile, pill, section, sidebar, panel colours, `run_async`) move from learnkit/bkmarkerkit into `hubgtk`; `look corners` then counts everywhere. L (decision 2)
- [ ] **D19, W15, S21** The same keys everywhere: Ctrl+1… pages, Ctrl+F or `/` the search, focus in the page's main field after switching. S each
- [ ] **W5** GTK's own spin buttons are red and green by accident. **W2** A long message widens the window. S
- [ ] **W7** Dim text is too faint in tokyo-night, solarized, rose-pine, nord, gruvbox; new values are in the entry. S

## Package 5: nothing freezes

- [ ] **L30** Each log is read up to 41 times per command: keep it per run. Nearly halves dashboard and stats. S
- [ ] **L31** khal costs about 0.4 s in every dashboard, planner, widget and Day page: cache it while the calendar folder is unchanged; **D12** the Plan page calls it seven times, and Now refreshes fully every minute, even hidden. S
- [ ] **S12, L33, S6** With a year of cards each card would take 0.5 to 0.9 s, and keys pressed meanwhile are lost: `rate --next` in one process, the next card fetched ahead, one key remembered. M
- [ ] **S13, M9** No `learn` on the window's main thread (0.2 to 1.4 s freezes). **S14** Today polls every 15 s. M
- [ ] **M5** Every pen stroke blocks 0.15 s, the eraser once per stroke: one background writer, one undo step. **M6** The eraser misses the sides of boxes. M
- [ ] **M2** ✔ Fast page turns in Books collide on one temp file. **M8** Both pages of a spread at once (now about 3.6 s). M
- [ ] **W4, W9** Every click in the widgets app freezes it for about 1 s: about 60 forks in `widgets`, and a stalled eww freezes it altogether. M
- [ ] **W11** `settings json` takes 1 s of CPU after every click: only the open tab. M
- [ ] **E1** bkmarker's Sort page works out suggestions for all rows on each reload (about 0.65 s for 100). **E2, E3, M10, S15** caches and lists that grow. S each
- [ ] **L20** Two changes to today's plan at once lose one; an empty plan file stops everything until the next day. S

## Package 6: day, made pleasant

- [ ] **D2, D3, D10** The quick line: `remind 5h tea` means in five hours; `day session start mathe 25` works; "so", "do", "mi" stay in the text. S
- [ ] **D8** It says what it understood ("mathe on Friday, 16:00, 45 min"). S
- [ ] **D5, D6, D11** Weekly series: changes do not rewrite past weeks; "only this one" or "from here on"; a moved session keeps its state. M
- [ ] **D7** Done or skipped can be taken back. **D18** The "how did it go" question can be waved away. S
- [ ] Layout of Now (**D13, D20, D15**): "plan my day" once; the circles next to their text, and tickable; tomorrow and open tasks in the empty lower part; the launcher row small; "late" says what it means, missed sessions offer "tomorrow". M
- [ ] Layout of Plan (**D17**): all-day events as a thin line on top, not repeated like appointments; calendar, lessons and sessions in different colours; the topic on a second line. M
- [ ] **D21** Evening shows the day's sessions and habits. **D22** Wind-down follows tomorrow's lessons. **D23** Web time by domain instead of "other". M each
- [ ] **D4** A session started after midnight is kept at 05:xx. S

## Package 7: learn, pages and plan

- [ ] **L24** A full day drops steps for tomorrow's test but keeps homework for the day after. S
- [ ] **L13, L14** Calendar tests get the wrong subject from single letters; topics below the first line are not read. S
- [ ] **L23** Knowledge from exercises does not fade, then after 90 days counts as never touched. S
- [ ] **S8** Tests can be changed and removed; the same one is not added twice. M
- [ ] **M12** Reader, tables and books: side lists fold away when something is open (now a page is 340 px wide). M
- [ ] **M3, M4** The reader's search stops at 200 hits inside the first document, and cuts its results off. S
- [ ] **S18** Today: homework once, plan and tests without scrolling. **S16** The question does not jump when the answer appears. M
- [ ] **S17** Ctrl+K also finds actions (next block, add card, add test, drafts). S
- [ ] **M16** Cached courses stay readable without a login. **M13** No dead controls on empty pages. S
- [ ] Small: **S9, S10, S11, S19, S22, M7, M11, M15, L22, L27, L28**. S each
- [ ] New: **M17** search in a school book (M); **S20** tutor talks survive closing (M)

## Package 8: bkmarker and seek

- [ ] **B2** ✔ Ctrl+Z ignores typed titles, tags and notes, or undoes something else instead. S
- [ ] **B1, U1** The video grid: arrow keys skip videos, one wide card per row. One fix: real columns. S
- [ ] **B3** `bkmarker app nix flakes` loses the search. S
- [ ] **B4** "Join them all" only for the same address, not for the same title. S
- [ ] **B5, B6** Nonsense finds 13 links, `c++` finds 200. **B7** Export everything that was written. S/M
- [ ] **E4** `seek --inside` shows nothing for 3.6 s the first time; its cache only grows. S
- [ ] **U3, U4** Sort and Ask pages. **F1** seek finds links by category and tag. **F2** Tags as buttons. S/M

## Package 9: tools, keys, dashboard

- [ ] **C9** The key list and the docs describe many keys wrongly: a description at the end of each binding, checked by `hub check`. M
- [ ] **C7** A focus block survives a suspend, sites stay blocked: a wall-clock timer. Reproduce with a suspend first. S
- [ ] **C5, C17** The restore test picks files that are never backed up; then run it monthly and let `health` report it. M
- [ ] **C2** "Weakest topics" in the weekly review are just the first five. S
- [ ] **W6, W16** Widgets overlap on smaller screens; long lines get a limit, the widgets app warns. M
- [ ] Small: **C10, C11, C12, C14, C15, C16, C18**. S each

## Package 10: the phone page, before the first `learn deploy`

No server is set up, so nothing is lost today. **Do not deploy before the first three.**

- [ ] **L1** ✔ The second sync overwrites what was reviewed on the phone. S
- [ ] **L2** ✔ A file is missing from the copy: the page never starts. S
- [ ] **L3** Fast answers are sent twice or lost. S
- [ ] **L15** The daily sync hardly ever runs. **L34** undo, **L35** pictures offline. S each

## Package 11: tests that would have seen this

- [ ] `docs/plan/sandbox` becomes `bin/sandbox` (recipe, selftest line, GUIDE), and `hub test-apps` gains a second run on it: every page of every app with real data, failing on a traceback or a new `Gtk-CRITICAL`. It now sees only the first page of an empty home. M
- [ ] Functional tests for `triage`, `cap`, `restore`, `review`; shellcheck also for `config/mode/*.sh`; more programs in `selftest` (list in tools.md, "Checked and fine"). M

## Not looked at

Real answers of Claude and the free models; live WebUntis, eduvidual and digi4school; pen and eraser by hand; notification buttons;
the calendar popup, wifi/bluetooth lists, on-screen levels and the overview; recording and dictation; suspend; `flash`, `lab`, the installer and its VM tests;
the Matura dates and rules against the law; the palettes by eye (their contrast was calculated). After packages 1 to 4, half an hour with `computer` on the real screen is worth it for these.
