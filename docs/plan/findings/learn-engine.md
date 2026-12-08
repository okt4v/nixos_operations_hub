# lrn: the study engine (config/learn/*.py, bin/learn)

Paths are relative to config/learn/. "Fake claude" = a stub script on PATH that returns a given answer. No phone server is configured at the moment (`server` in learn.conf is empty), so L1, L2, L3 and L15 bite the first time `learn deploy` is used.

## Bugs

### L1 `learn sync` overwrites the phone's new reviews with the laptop's old copy  [P1 data loss] [size S]
- Where: cli.py:889-891 (`sync`, steps 2 and 3)
- Evidence: REPRODUCED with the same two rsync calls on local folders. First sync: both sides have reviews-web.jsonl with 1 line. The phone adds a line (server: 2). Second sync: server 1, laptop 1. Step 2 pushes all of `.log/`, also the older reviews-web.jsonl, and rsync without `-u` replaces the newer file; step 3 then pulls the damaged one. Every sync after the first loses what was reviewed on the phone since the last one.
- Fix: each side sends only its own files. Push `.log/` with `--exclude '*-web.jsonl'` (better: include only `*-<L.DEVICE>.*`), pull with `--exclude '*-<L.DEVICE>.*'`. Pull first, then push. Do not rely on `-u` alone (clocks). Add a case to check.py with two local folders (let `sync` take the target path).

### L2 `learn deploy` leaves out router.py: the phone page does not start  [P1 crash] [size S]
- Where: cli.py:922 (list of files), learn.py:43 (`import router`)
- Evidence: REPRODUCED: exactly the copied files (learn, formulas, planner, untis, web) in a folder of their own, `python3 web.py`: `ModuleNotFoundError: No module named 'router'`. The unit has Restart=on-failure, so it loops; deploy still prints the address. planner.py also needs edu.py, which is missing too (only used if planner is imported there).
- Fix: add router.py (and edu.py) to the list, or copy `*.py`. After the restart, request the page once (`curl -f`) and say if it does not answer. check.py: copy the same list to a temp folder and `import web`.

### L3 Phone page: grades are sent several times, and can be lost, when answering faster than the network  [P1 data loss, wrong intervals] [size S]
- Where: web.py:85-87 (`sync()` in the page), web.py:200-218 (`do_POST`)
- Evidence: REPRODUCED by running the page's own pending/setPending/sync in node with a 300 ms network and a grade every 100 ms: the server got `c1,c1,c2,c1,c2,c3`. With the third request failing: server `c1,c1,c2`, waiting on the phone `[]`: the grade of c3 is gone. Two requests run at once and each removes `p.length` items from the front. A lost response after the server has written also doubles the batch. A grade logged 3 times changes the schedule (second "good": 21 days instead of 11).
- Fix: in the page one request at a time (a `busy` flag, run again if more is pending) and remove the sent items by `id`+`t`, not by count. On the server skip items whose (id, t) is in the log already (round t to 0.1 as `L.log` does). In `L.read_log("reviews")` also drop exact (id, t) doubles, which repairs existing logs.

### L4 Ticking homework in today's plan does not tick the homework, and writes junk into planner.json  [P1 wrong result] [size S]
- Where: cli.py:154 (`do_plan`) and cli.py:249 (`go`) call `planner.tick(hw, ...)` with a string; planner.py:243 expects a list of ids
- Evidence: REPRODUCED: homework 12345 (five digits) in the plan, `learn plan done <n>`: planner.json gets `"homework": {"8":…, "1":…, "4":…, "2":…}`, the homework itself stays open. The window's ✓ on Today runs the same command (learnapp.py:951).
- Fix: pass `[blocks[i]["hw"]]` and `[b["hw"]]`. In `tick`, refuse a str. `tick` also rewrites the plan file that `do_plan`/`go` hold in memory: do the tick after `save_plan`. On load drop keys of one character.

### L5 One AI answer with `"score": "85"` breaks every command for good  [P1 crash] [size S]
- Where: the unchecked score is logged in cli.py:504, 546, 738; more.py:442, 537, 909; school.py:318. It crashes in learn.py:549/556 (`mastery`), :880 (`progress`)
- Evidence: REPRODUCED with a fake claude that answers a blurt with `"score":"85"`: the blurt looks fine, afterwards `learn`, `learn topics`, `learn json dashboard` and `learn due --bar` all end in TypeError. The log is append-only, so it stays broken until the line is removed by hand.
- Fix: one helper `L.score(x)` (number or numeric string, clipped to 0-100, else None) applied in `L.log` for the key `score`, and again in `read_log` so that old lines are harmless. Case in check.py.

### L6 German ordinals and dates at the start of a card are cut off, and cards vanish  [P1 wrong result] [size S]
- Where: learn.py:162 (`re.sub(r"^[-*+]\s+|^\d+\.\s+", "", line)`)
- Evidence: REPRODUCED: `1. Weltkrieg :: 1914-1918` and `2. Weltkrieg :: 1939-1945` both get the front "Weltkrieg" and the same id, so the second is dropped without a word. `28. Juni 1914 :: Attentat…` becomes "Juni 1914". History, grammar ("1. Person Plural"), maths ("1. Ableitung").
- Fix: strip only bullets (`-*+`). Numbered card lists are not a documented form. Ids: a card that now begins with a number gets a new id, so when the new id has no reviews and the old one (stripped) has, use the old one (only for the first card that claims it). No topic file with cards exists yet in the user's data (0 cards), so doing it now needs no migration at all.

### L7 A cloze with nested braces is cut in the middle of the formula  [P2] [size S]
- Where: learn.py:138 (`CLOZE`), also used by `clean_card` and school.py:379
- Evidence: REPRODUCED: `Die Ableitung ist {{$e^{x^{2}}$}} hier` gives front `[…]$}} hier`, back `$e^{x^{2`. `$\frac{{1}}{2}$` becomes a cloze. The prompts ask Claude for "formulas as cloze", so this will come.
- Fix: a small scanner `gaps(line)` that finds `{{`, counts braces to the matching `}}`, and ignores `{{` that lies inside `$…$`. Keep the ids of simple gaps (check.py has the test).

### L8 `clean_card` eats a leading minus and markdown  [P2] [size S]
- Where: learn.py:1324 (`lstrip("-*• ")`)
- Evidence: REPRODUCED: `-5 °C in Kelvin :: 268,15 K` is stored as `5 °C in Kelvin :: 268,15 K` (a wrong card); `**Photosynthese** :: x` as `Photosynthese** :: x`. Every way to add a card goes through it (learn add, AI cards, drafts).
- Fix: `re.sub(r"^\s*[-*•+]\s+", "", line)`: a bullet needs a space after it.

### L9 Image cards do not work when the file name has a space  [P1 wrong result] [size S]
- Where: learn.py:181 (`\[\[occlude (\S+) …`), written by more.py:132 (`add_occlusions`); the name is kept by `free_name` (more.py:91)
- Evidence: REPRODUCED: `learn occlusions "/tmp/mein bild.png" mathe/bild` says 1, the card is of kind "basic" with the front `[[occlude images/mein bild.png 0.1000 …]]`.
- Fix: `(\S.*?)` before the four numbers in the pattern (old cards then work again), and `free_name` writes a name without spaces.

### L10 A card with an interval of days is due only at the hour it was last reviewed  [P2, every day] [size S]
- Where: learn.py:435 (`due = t + n * DAY`), :466 (`queue`), :480, :541
- Evidence: REPRODUCED: reviewed at 21:00 with an interval of 3 days: on the due day 0 cards at 7, 16 and 20 h, 1 at 22 h, while the forecast counts it as today all day. Studying in the afternoon after an evening session shows little or nothing, the plan made in the morning counts too few, and reviews drift later every day.
- Fix: in `queue`, `new_allowance`, `mastery`: a state whose last grade is not 1 is due when `due < day_start() + DAY` (the 4 o'clock day); grade 1 keeps its 5 minutes. One function `is_due(state)`. Leave `due` in the state alone.

### L11 Cards graded "again" at the end do not come back in the window  [P2] [size S]
- Where: learn.py:433 (due in 5 minutes), cli.py:980 (`json next`); in a cram learn.py:463 hides them for 30 minutes
- Evidence: REPRODUCED: one card, `learn rate <id> 1`, `learn json next` gives `{"left": 0, "card": null}`. The terminal puts it back after 4 cards, the window says it is finished although the last failed cards were never answered.
- Fix: in `json next`, when nothing else is left, take cards with g == 1 that are due within 20 minutes (what Anki does), the earliest first. Same for cram: only hide cards whose last grade was not 1.

### L12 FSRS-5 without its linear damping: cards forgotten twice stay on tiny intervals  [P2 wrong result] [size S]
- Where: learn.py:428 (`d = d - W[6] * (g - 3)`)
- Evidence: CODE and simulated. FSRS-5, whose default weights are used here, changes the difficulty by `-w6 * (g - 3) * (10 - d) / 9`. Grades 3,3,1,3,3,1,3,3,3,3,3: difficulty 10.0 and intervals 2,3,5,7,10 days after the second lapse now; 7.8 and 3,7,16,35,73 days with the damping. Hard cards are asked several times more often than the retention setting wants.
- Fix: add the factor. The state is replayed, so nothing has to be migrated; delete fsrs.json if it exists (it was fitted to the other formula). Put a known FSRS-5 sequence into check.py.

### L13 The subject of a calendar test is guessed from single letters in the description  [P2 wrong result] [size S]
- Where: learn.py:971-976 (`tests`)
- Evidence: REPRODUCED: `learn test add 2026-12-15 geschichte "Kapitel 3 d und e" Test` is listed as deutsch; `physik "S. 4-9, M3"` as mathe. The plan, the readiness and the cram block are then for the wrong subject. The same entry is also not merged with the WebUntis one, because the subject differs.
- Fix: look in the title first, names longer than 2 letters before short ones (as edu.guess does); short names never in the description. Also TESTWORDS (learn.py:951): `test` and `exam` as whole words or word ends (`\w*test\b`, not "Protestmarsch", "latest": REPRODUCED as a test).

### L14 Only the first line of a calendar entry's description is read  [P2] [size S]
- Where: learn.py:958-965 (`tests`: khal output split by lines)
- Evidence: REPRODUCED: "Chemie Test" with the description "Stoff:\nAtombau und Periodensystem\nChemische Bindung" has no topics although both are in topics.md.
- Fix: a record separator in `--format` (`\x1e` at the start of each entry), split by that instead of `splitlines()`; or `khal list --json start-date-long --json title --json description`.

### L15 The automatic daily sync with the phone hardly ever runs  [P2] [size S]
- Where: cli.py:102 (`show_today`: only when today's plan file does not exist yet)
- Evidence: CODE: the wallpaper widget (`widget` field plan), `learn json dashboard` and `learn nudge morning` all call `L.plan()`, which writes the file, before anyone types `learn`. The window never syncs at all. GUIDE.md:850 promises it.
- Fix: a stamp `.log/synced` instead of the plan file, and the existing timer hub-learn-untis (or `dashboard`, in the background) calls `sync(quiet)` when it is older than some hours. Needs L1 first.

### L16 Text written in the terminal is lost when Claude fails  [P1 data loss] [size S]
- Where: ui.py:122 (`editor` unlinks the file before anything is done with the text); used by blurt, feynman, essay, translate, lesson
- Evidence: REPRODUCED: `learn essay deutsch` with an 80-word text and a claude that exits 1: "learn: claude failed:", no temp file left, no essay saved. The same for "too short" (`die`) and for a limit that is reached.
- Fix: write the editor's text to `~/.cache/learn/unsent/<kind>-<time>.md`, remove it once the result is stored, and name the path in the message (`learn essay deutsch <file>` takes it again). Essay and blurt should store the student's text before asking Claude.

### L17 The essay's task typed into the template never reaches Claude  [P2] [size S]
- Where: more.py:503-505 (`essay` looks for `%% task:` in a text from which ui.py:123 has removed all `%%` lines)
- Evidence: REPRODUCED: template edited to `%% task: Leserbrief zum Handyverbot`; the prompt says "Task: (not given: …)". The mark for "Aufgabenerfüllung" is then worthless.
- Fix: let `editor` return the raw text too (or a keep-prefix), read the task from that.

### L18 A Claude error is stored as an answer  [P2] [size S]
- Where: learn.py:1230-1238 (`talk`: `is_error` is only checked when `live`)
- Evidence: REPRODUCED without a login: `learn chat mathe` prints `{"reply": "Not logged in · Please run /login"}` with exit code 0 and logs a tutor event (XP, streak). `learn practice aba {"do":"talk"}` does the same and writes it into ai-logs/ and a row into the AI_LOG.md of the paper, which has to be handed in. A used-up limit comes the same way. books.py:1001 waits for a SystemExit ("No conversation found") that the non-live way never raises.
- Fix: check `r.get("is_error")` in both cases.

### L19 Answers in an unexpected shape end in a traceback, half saved  [P2] [size M]
- Where: learn.py:1273 (`json_from`) and its about 20 callers (`… or {}` then `.get`)
- Evidence: REPRODUCED with a fake claude: a list instead of an object: `AttributeError: 'list' object has no attribute 'get'`; `"wrong": ["falsch: x"]` instead of objects: AttributeError in cli.py:545 after the file was begun and before the event is logged. `[{"a":1},{"b":2}]` without a fence gives None; `{"a": 1} und {ok}` too; an undoubled `\underline`/`\underbrace`/`\uparrow` makes the whole answer unreadable (`\u` is excluded from the repair); `\notin`, `\nu` become a line break.
- Fix: `json_from(text, shape=dict)`: try `raw_decode` from the first `{` or `[` (stops at the end of the value), return None for the wrong type; double `\u` unless 4 hex digits follow; add nu, notin, ni, tilde, top, bot, bullet, rangle, rm to TEX. A helper `items(res, key, dict|str)` that keeps only well-formed entries, used for wrong, mistakes, errors, cards, tasks, questions. `L.claude` could ask once more when the answer is unreadable.

### L20 Today's plan: two changes at once lose one, and an empty file breaks everything  [P2] [size S]
- Where: learn.py:1151-1166 (`plan`, `save_plan`), cli.py `do_plan`/`go`, planner.py:250-255, 283-295
- Evidence: REPRODUCED: two `learn plan done` at the same time: one tick lost in 14 of 15 runs (the window starts commands side by side, the WebUntis timer also writes the plan). `go` keeps the plan in memory for the whole block and writes the old one back at the end, over everything changed in those 25 minutes (CODE). An empty plan file (power lost while writing, the write is not atomic): `learn`, `learn plan redo` and the dashboard end in JSONDecodeError until the next day.
- Fix: `change_plan()` like `planner.change()` (lock, read, write, os.replace), blocks identified by a small id instead of the position; `plan()` makes a new one when the file cannot be read. `go` marks the block at its end inside `change_plan()`.

### L21 Books: a stroke drawn while a sync is running is deleted  [P1 data loss] [size S]
- Where: books.py:721-763 (`sync`: load_marks, then one request per changed mark, then save_marks of the old copy); `set_mark`, `add_native` have no lock either
- Evidence: REPRODUCED with a stubbed server (0.3 s per request): page has 1 stroke, sync starts, `set_mark` with 2 strokes during the push: 2 saved, after the sync 1, nothing waiting. The window syncs 3 s after each stroke, so writing on goes straight into this.
- Fix: a lock per book around read-change-write only. In `sync`: after the requests load the marks again under the lock and change only entries whose `t` is still the one that was pushed; a newer one stays dirty.

### L22 `learn unrate` stops working after one broken log line  [P2] [size S]
- Where: learn.py:362-367
- Evidence: REPRODUCED: a cut-off line in reviews-<device>.jsonl (which `read_log` skips on purpose): `learn unrate` always fails, so undo in the window does nothing any more. check.py misses it because the broken line is in the other device's file. The next record written after a cut-off line is glued to it and lost as well.
- Fix: skip bad lines one by one. `log()`: when the file does not end in a newline, write one first.

### L23 Mastery from exercises does not fade; after 90 days it is "not started"  [P2 wrong result] [size S]
- Where: learn.py:550-558 (`mastery`)
- Evidence: REPRODUCED: one blurt with 95 %: mastery 95 after 1, 60 and 89 days, None after 91. The weight cancels out when there is only one source. The docstring says it fades over 30 days. A Matura topic therefore counts as fully known for 3 months (no "weak" block, "ready" for a test) and then as never touched ("Matura topic not covered yet").
- Fix: multiply the score itself by a forgetting curve (e.g. retrievability with a stability taken from `topic_due`), keep a floor instead of None once something was done; "begun" is a separate yes/no.

### L24 On a full day the plan drops steps for tomorrow's test, but keeps homework for the day after  [P2] [size S]
- Where: learn.py:1130-1134 (cut to the goal; only review and homework are exempt), :1055 (homework first)
- Evidence: REPRODUCED: test tomorrow with two topics, four homeworks due in 2 days: the plan has all four homeworks (80 min) and one of the two test steps.
- Fix: priority: homework due tomorrow or today, steps and cram of tests in 0-2 days (exempt from the cut as well), then later homework (only what fits).

### L25 German CSV files: 1,381 is read as 1381, some files are split at the decimal comma  [P1 wrong result] [size S]
- Where: tables.py:19 (`NUM` takes a comma as the thousands sign), :59 (choice of the separator)
- Evidence: REPRODUCED: `Jahr;Inflation;Wachstum / 2020;1,381;-6,3` gives 1381 for 1,381 and the text "-6,3". `a;b;c / 1,5;2,5;3,5` is split at the commas (`'a;b;c'`, 1, '5;2', …). This is the form of Statistik Austria, OeNB and German Excel, and the page is there for the data of the ABA: means, charts and the fit would be wrong without a sign of it.
- Fix: separator: prefer the one whose count is the same in (nearly) all lines and above 0, also in the first line. When it is `;` or a tab and cells match `\d+,\d+` without a `.`-decimal anywhere in the first 400 rows: decimal comma (and `.` as thousands). Keep the guess in `meta` and show it. Raise the cache prefix `2|` so that old copies go.

### L26 Vectors, matrices and roots are unreadable in the window and the terminal  [P2] [size S]
- Where: formulas.py:48-113 (`_conv`)
- Evidence: REPRODUCED: `\begin{pmatrix}1\\2\end{pmatrix}` → "beginpmatrix1; 2endpmatrix"; `\begin{cases}…` the same; `\sqrt[3]{x}` → "√([)3]x"; `\overrightarrow{AB}` → "overrightarrowAB". Vectors are a big part of the 7th year.
- Fix: environments: pmatrix/bmatrix/matrix as `(1 | 2)` with `;` between columns, cases as `{ … ; …`; `\sqrt[n]` as ⁿ√(); overrightarrow like vec over several letters.

### L27 Latin forms come from the free models although Latin is "always Claude"  [P2] [size S]
- Where: more.py:206 (`free=lang` passes "la", `hard` holds "latein")
- Evidence: CODE: `router.wants_free("la", "mathe physik chemie latein")` is True.
- Fix: `free=FORM_SUBJECT[lang]`.

### L28 The weekly report sends learn.conf with the phone page's token to Claude  [P2 privacy] [size S]
- Where: more.py:957 (`"settings": L.conf()`)
- Evidence: CODE: `deploy` writes `server` and `token` into learn.conf; the whole dict goes into the prompt.
- Fix: only goal, block, new, cap, retention.

### L29 Smaller parser and card traps  [P3] [size S]
- Where / Evidence, all REPRODUCED unless marked:
  - learn.py:171: `Q:/A:` pairs without a blank line between them become one card (back "1\nQ: zwei\n2"). End the card at the next `Q:`.
  - learn.py:194-197: `anfangen ::: begin` and `anfangen ::: start`: the second "anfangen" card is dropped silently; only `learn lint` says so. `learn add` and the drafts should say "this question exists".
  - more.py:249-274 (`leeches fix`, CODE): cards of one file are rewritten from the top down, after a split into 2-3 lines the rest are "moved" and skipped; cloze cards never match because the front holds "[…]". Go bottom up as `lint` does and compare with `c["back"]`.
  - cli.py:724 (CODE): `sheet check` takes sheets by `startswith(topic + "-")`, so "vektoren" also finds "vektoren-in-der-ebene-…". Match the date after the topic.
  - learn.py:1039, 479: `new = viele` in learn.conf: ValueError everywhere. Fall back to the default and say it once.

## Efficiency

Measured in the sandbox. "real" = the user's data now (0 reviews), "big" = 2,430 cards, 14,400 reviews, 3,000 events (about a year).

| command | real | big |
|---|---|---|
| any command at all (Python and imports) | 105-115 ms | |
| json next (after every card) | 170 | 260-300 |
| due --bar | 111 | 310 |
| json planner | 520 | 710 |
| json dashboard | 520 | 1,120 |
| json overview 30 | 560 | 1,720 |

### L30 The logs are read and replayed again and again in one run  [P2] [size S]
- Where: learn.py:313 (`read_log`), :440 (`states`); stats.py, planner.py
- Evidence: REPRODUCED (profile): dashboard: `read_log` 22 times, `states` twice, 57,700 `step`s for 14,400 reviews; overview: `read_log` 41 times, `reviews` 13 times, 4 times `progress`. A trial in the copy that keeps `read_log` and `states` per process: dashboard 1,406 → 807 ms, overview 1,889 → 977 ms, next 299 → 212 ms.
- Fix: memo per (kind, names+mtime+size of the files), so `web.py`, which lives on, stays right; cleared by `log()`. Callers must not change the records: `reviews()` sets `r["sub"]`, do it once. `retention_stats`, `history` and `by_hour` each replay only to know the time of the previous review: a dict id → last t is enough, no `step`.

### L31 khal costs 350-450 ms in every dashboard, planner, widget and bar call  [P2] [size S]
- Where: learn.py:958 (`tests`)
- Evidence: measured: `json dashboard` 507 ms with it, 138 ms for the space quant, which skips it.
- Fix: cache the parsed list in `~/.cache/learn/khal.json`, valid for the same day and while the calendar folders khal reads have the same mtime (check where they are in the khal config).

### L32 `learn draftsbar` starts the whole engine every minute to count cards in a small file  [P3] [size S]
- Where: config/waybar/config `custom/drafts` (interval 60), cli.py:957
- Evidence: 115 ms each, 1,440 times a day; `jq '[.[].cards|length]|add'` on the same file takes 6 ms.
- Fix: answer `draftsbar` in bin/learn with jq before Python starts, or make it `"interval": "once"` with signal 15 sent by whatever changes the drafts. In general: the imports of urllib.request in router/edu/untis (20 ms), http.cookiejar in books, zipfile/tables/aba only inside the functions that use them; in cli.py import books, classroom, aba, matura and school per command. Expected: about 50 ms instead of 110 for rate, next and due.

### L33 Review in the window: two processes between two cards  [P3] [size S]
- Where: cli.py:1096 (`rate`), learnapp.py:1390-1404
- Evidence: big: rate 130 ms, then json next 260-370 ms: 0.4-0.5 s of waiting after each grade, more every month.
- Fix: `learn rate … --next=<where>` prints the next card in the same run (saves one start); with L30 about 0.2 s. `pkill waybar` in the background.

## UI
Nothing of its own (no GUI in this part). For the terminal: L16-L18 are the misleading ones.

## Features

### L34 Undo on the phone page  [P3] [size S]
- The window and the terminal can take a grade back, the page cannot, and thumbs slip. Keep the last graded card in the page: while it is still pending, remove it from the list; else send `{"id", "undo": t}`, which `do_POST` writes like `L.unrate`. After L3.

### L35 Pictures for the offline batch  [P3] [size S]
- web.py: the page keeps the cards for the bus, but the image of an image card is loaded only when it is shown, so without signal there is an empty box. After `load()`, fetch the images of the batch once, so the service worker (or `caches` directly) has them. CODE.

### L36 selftest should cover what broke here  [P2] [size S]
- check.py tests parsing and replay well but nothing else. Add: L1 (two folders), L2 (import of the deployed files), L4, L5, L6-L9, L10, L13, L22, L25 as small cases; all run without network and Claude.

## Checked and fine
- Replay is independent of the order of files and devices; undo lines drop exactly one grade, also several in a row; ids are stable.
- planner.json and matura.json: lock, atomic write; a broken matura.json is never overwritten (planner.json would be: use `matura.read` there too).
- web.py security: with a token everything except the manifest answers 403; `/img` cannot leave the learn folder (`../` gives 404), the cookie is HttpOnly and SameSite=Strict. `/img?p=learn.conf` hands out any file of the folder, but only to someone who has the token. A malformed body (a list, `"t": "x"`) drops the connection with a traceback, the server goes on.
- eduvidual: the token goes only to the site's own file addresses, foreign sign-in links are refused, file names are cleaned; WebUntis: a failed fetch keeps the cache, a refused key is tried once a day.
- Merging WebUntis and eduvidual homework (48 real entries), moved tests keep their topics.
- Matura: forms, hours, marks (`final`), "ausgezeichneter/guter Erfolg", the chance of the draw, dates for 2028 as written in the file.
- Streak, XP and the 4 o'clock day over a clock change (off by at most one hour at 4-5 in the morning in `history`).
- FSRS apart from L12; `optimize` about 1 s per pass with 14,400 reviews.
- router.py: no tools, no files, every failure falls through to the next one.
- About 40 read-only commands ran without a traceback on the copied data (`homework`, `untis`, `edu` only say "not signed in" there); `learn selftest` passes.

## Not tested
- Real answers of Claude, OmniRoute, OpenCode (no login in the sandbox): only code and faked answers.
- WebUntis, eduvidual and digi4school servers (no credentials): only the caches and the code.
- `learn deploy`/`sync` over ssh: the same rsync calls were run on local folders, the server start with the same files.
- The page in a real phone browser and its service worker: its send logic was run in node.
- oldoffice.py with real .doc/.ppt files, speech (piper), LaTeX PDFs.
- The Matura dates and the law against the sources on the web.
