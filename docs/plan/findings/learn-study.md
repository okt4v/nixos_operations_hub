# lst: study half of learn-app (learnapp.py, learnkit, practice, planner, stats, charts, draft, homework, exam)

Method: headless sway sandbox with a copy of the home. Extra test data in the copy: 3006 generated cards (5 subjects x 20 topics x 30), 11130 review lines. A driver (`drv.py` in the sandbox home) imported learnapp and called Window methods; keys went through `wtype -s 400` (see "Not tested": the sandbox's `vt key`/`vt click` do not reach GTK).

## Bugs

### S1 Review says "Nothing due right now ✓" when `learn` failed, and finishes the plan block  [P1 wrong result] [S]
- Where: learnapp.py:1291-1296 (`next_card.got`: `self.show_next(d or {})`), 1318-1333 (empty-card branch calls `self.worked("review")`), learnkit.py:54-66 (`json_async` returns None on any non-JSON output).
- Evidence: REPRODUCED. Put a file with invalid UTF-8 in `~/doc/learn/mathe/bad.md` (`printf '# x\n- a :: \xff\xfe\n'`): `learn json next` dies with a UnicodeDecodeError traceback. In the window Review shows a full green progress bar, "Nothing due right now ✓", "0 left", the sidebar due badge disappears. Today shows the honest "learn did not answer (learn json dashboard)" in the status line, Review does not. If the review block of the plan is open, `worked("review")` marks it done.
- Fix: in `next_card.got`, if `d is None` show an error state ("could not read the cards: <stderr>", button "try again"), do not call `show_next`/`worked`. Let `json_async` pass the stderr text to `done` (second argument) so every page can show it.

### S2 Tutor shows Claude's error as the tutor's answer, counts it as success and keeps its session  [P2] [S]
- Where: engine config/learn/learn.py:1236 (`talk`: only `if live and (not r or r.get("is_error"))` checks `is_error`; the non-live path used by `learn chat` returns `r["result"]` even when `is_error` is true), window learnapp.py:1723-1737 (`send_chat.done`).
- Evidence: REPRODUCED. No Claude login: Tutor, send a message: a normal-looking grey tutor bubble "Not logged in · Please run /login" appears (no "(no answer: …)" like the failure branch intends). Then `chat_log` gets ("ai", error), `chat_sid` is set to the failed session id (the next turn does `--resume` of it), `worked("tutor")` finishes the plan block "unclear", and "cards from it" would send the error text to Claude. Write, Practice and Planner failures are shown correctly ("The check failed (your text is still here)", "That did not work / try again").
- Fix: in `talk` check `r.get("is_error")` for the json path too (`sys.exit("learn: claude failed: " + result)`); then the window's existing `except ValueError` branch is used. Same for every other `L.talk` caller.

### S3 Tutor: the typed message is gone after a failure  [P2] [S]
- Where: learnapp.py:1712-1718 and 1730-1731.
- Evidence: CODE+REPRODUCED. `send_chat` clears `c_entry` before the call. On failure the waiting bubble becomes "(no answer: …)", the entry stays empty, `chat_log` keeps the unanswered ("me", msg). A long question must be retyped; resending the text sends it twice into `chat_log`. The mock interview already does it right (learnexam.py:264-271 puts the text back and pops the log entry).
- Fix: on failure `self.c_entry.get_buffer().set_text(msg)` (when the entry is empty) and `log.pop()`; add a "send again" under the bubble.

### S4 Window cannot be narrower than about 1250 px or lower than 809 px  [P2] [S]
- Where: learnapp.py:352 (`Gtk.Stack` is homogeneous by default, so the widest page sets the minimum of every page), 307-339 (sidebar: 16 rows + model picker without a scroller, min height 809).
- Evidence: REPRODUCED. `swaymsg resize set 700 560` gives a 1100x809 window. Measured minimum widths: Stats 992 (with data), Books 895, Today 840, Review 732; sidebar 228 px. So with data the window is at least 992+228+32 = ~1250 wide. A half-screen tile on a 1920 monitor (960) or a 768 px laptop screen clips the window (the right column of Today and the stats tabs are cut off, not scrolled).
- Fix: `Gtk.Stack(hhomogeneous=False, vhomogeneous=False)`; put `self.nav` in a ScrolledWindow (vexpand, no horizontal policy) so the sidebar can shrink; let the Stats tab row and Practice grid wrap (FlowBox / fewer tabs in a dropdown below ~900); Today's right column (`right.set_size_request(310)`) could drop below the plan when narrow (Gtk.Paned or a width check in `size-allocate`).

### S5 Drafted cards: "you have it" duplicate check does nothing when you come from Today  [P2] [S]
- Where: learndraft.py:163 (`for c in self.cb_all`), learnapp.py:2091 (`cb_all = []`), filled only by `load_cards` (2145).
- Evidence: CODE. `cb_all` is empty until the Cards page was shown once in this window. The Today button "44 drafted cards to check" (learnapp.py:835) and the notification after "cards from a file"/Planner go straight to `go("draft")`, so the duplicate cards come pre-ticked and "keep N cards" writes them twice.
- Fix: `load_draft` should `json_async(["cards"], ...)` itself (or share a `self.cards()` loader), then `show()` per row; or do the check in `learn practice keep` (engine, one place, also protects the terminal).

### S6 Keys pressed while the next card is loading are lost  [P2] [M]
- Where: learnapp.py:1287-1296, 1365-1368 (`reveal` returns when `self.card` is None), 1390-1393 (`rate` when `rv_busy`).
- Evidence: CODE+measured. After a rating the window waits for `learn rate` (0.24 s) and then `learn json next` (0.62 s with 3000 cards) = ~0.9 s with no card. Space/3 typed in that gap are dropped silently, so a fast reviewer presses Space for nothing and thinks the key did not work.
- Fix: see S10 (remove the wait); additionally remember one pending key (space, j k l, 1-4) while `rv_busy` and replay it in `show_next`.

### S7 Escape throws a running drill away, no confirmation; the mock interview lives only in memory  [P2] [S]
- Where: learnapp.py:642-657 (Escape: first closes focus, then `practice_escape`), learnpractice.py:147-152, learnexam.py:203 (`iv_log` only in memory), on Review/Today a stray Escape closes the whole window (line 656).
- Evidence: CODE. In a 30 minute mock interview or a long probability answer, two Escapes (the first only leaves the text field) end it and the log is gone. The first Escape's message says "Escape again closes the window" even inside Practice, where it goes to the overview instead.
- Fix: in `practice_escape` ask (inline "end it? Esc again") when `pr_id` is a drill with something typed or `iv_log` is non-empty; write `iv_log` to `~/.cache/learn/interview.json` and offer "resume". On Review/Today do not close the window with a bare Escape (go to Today first); the message should depend on the page.

### S8 Planner: tests cannot be edited or removed; "+ test" keeps its fields and makes duplicates  [P2] [M]
- Where: learnplanner.py:90-147 (no buttons on a test), learnapp.py:1008-1037 (`add_test_button`), config/learn/cli.py:1148 (`learn test` only lists/adds), learn.py:757 (`add_test` writes a khal event).
- Evidence: REPRODUCED in CLI. Adding "12.12.2026 mathe Terme PÜ" twice makes two khal events and two rows. In the window a wrong date or subject cannot be fixed (only in khal), and the popover keeps the old text after "add".
- Fix: per test panel a `⋯` menu: "change date", "delete" (khal `edit`/`delete` by uid; `learn test rm <key>`), and an `add_test` that refuses an event with the same date and title. Clear `date`/`tops` after a successful add.

### S9 Cards list: the status pill sets the column, so rows do not line up  [P3] [S]
- Where: learnapp.py:2178-2185 (pill "new"/"due"/"22.12" have different widths).
- Evidence: REPRODUCED (screenshot): the card title starts at x=278 for "due"/"new" and x=290 for date pills.
- Fix: `pill.set_size_request(54, -1)` and `set_xalign(0.5)` in that row (as the plan row does for `kind`, learnapp.py:928).

### S10 Homework tick is not undone when saving fails, and the list jumps  [P3] [S]
- Where: learnhomework.py:116-122.
- Evidence: CODE. `hw_tick` -> `load_homework` rebuilds the whole body (`clear(self.hw_body)`): the scroll position goes back to the top after each tick, and a failed `step_async` only says the error while the box stays ticked.
- Fix: keep the vadjustment value across `fill_homework`; on failure `c.set_active(not on)` with a handler block.

### S11 Practice error screen has no keyboard path  [P3] [S]
- Where: learnpractice.py:189-197.
- Evidence: CODE+REPRODUCED. After "That did not work" Enter does nothing (`pr_enter` is None after `pr_clear`), "try again" has no focus.
- Fix: `self.pr_enter = again` and `btn.grab_focus()` in `fail`.

## Efficiency (3006 cards, 11130 reviews, real engine, measured in the sandbox)

### S12 Every card costs ~0.9 s of waiting: two `learn` processes that replay the whole log  [P2] [M]
- Where: learnapp.py:1404 (`rate`), 1296 (`next`), 1412 (`undo_rate`, synchronous).
- Evidence: MEASURED. `learn rate` 0.24 s, `learn json next` 0.62 s (0.11 s with only 6 cards, so it grows with the log), `learn unrate` 0.37 s on the GTK main thread (window frozen). `learn json dashboard` 2.74 s, `overview` 3.34 s, `today` 1.40 s, `planner` 1.40 s, `cards` 0.70 s, `topics` about 0.4 s.
- Fix: (a) engine: cache the FSRS replay (pickle keyed on size+mtime of the `.log/reviews-*.jsonl` files, append only: replay just the new lines); (b) `learn rate ... --next` answering with `{rated, next}` in one process; (c) prefetch the next card while the current one is shown (`json next` for the card after, skipping ids already shown), so Space shows the next card at once; (d) `undo_rate` through `learn_async`.

### S13 Synchronous `learn` calls on the GTK main thread  [P2] [M]
- Where: learnkit.py:32 (`learn_json`), used by: `open_review` learnapp.py:1279 (every visit to Review: measured 0.42 s freeze), `start` 1043/1079 and `finish_block` 1099 (`learn json today`: 1.4 s freeze when pressing ▶), `left_of` 1117, `load_pickers` 691, `load_cards` 2139, `load_grades` 2271, `load_draft` (learndraft.py:73), `pl_topics_button.fill` learnplanner.py:265, image card `masked` learnapp.py:1341; `run_then` 668 (plan ✓/skip/↑, "+ test" with khal, mark add); `load_stats` calls `track_save(True)` (learnapp.py:468-475, `subprocess.run`, timeout 10 s) before every Stats visit.
- Evidence: MEASURED (`show_page("review")` blocks 0.417 s) and CODE.
- Fix: replace by `json_async`/`learn_async` with the same callbacks (`run_then` already has the `then`); the topics list is the same everywhere: one cached `self.topics` refreshed by one async call at start and on `on_active`.

### S14 Today polls `learn json dashboard` every 15 s (2.7 s of CPU each at this size)  [P3] [S]
- Where: learnapp.py:553-556.
- Evidence: MEASURED, 18% of one core while Today is visible with a big log. The 6 tiles and the plan only change after a review or a block.
- Fix: poll only when the window is active (`self.is_active()`), every 60 s, or refresh on `notify::is-active` + after actions; combined with S12(a) this drops to nothing.

### S15 Cards page rebuilds 400 rows per keystroke (0.135 s)  [P3] [S]
- Where: learnapp.py:2150-2195 (`fill_cards`).
- Fix: reuse `Gtk.ListView` with a `Gio.ListStore` + `Gtk.FilterListModel` (rows only for what is visible), so also the "first 400 shown" cap disappears.

## UI

### S16 Review card: question jumps up when the answer appears, large dead area  [P3] [S]
- Where: learnapp.py:1237-1261 (`rv_space`, spacer below).
- Evidence: REPRODUCED (screenshot): the front text sits at y=377, after Space at y=369 (the two vexpand spacers re-balance); at 1280x800 about 200 px above and below the text are empty.
- Fix: anchor the front at a fixed top margin (no spacer above, or `valign=START` with 60 px) and let the answer open below it.

### S17 Ctrl+K only knows pages  [P3] [S]
- Where: learnapp.py:579-614.
- Evidence: REPRODUCED. "draft", "report", "focus", "add card", "new test", "images" find nothing (`ALIAS` and `SUB` are not searched); description text gives noise ("ra" lists Review, Practice, Books, Matura, Library, Grades).
- Fix: also list actions (start next block, 25 min focus, write a card, add test, weekly report, drafts) and sub pages; rank name prefix, then name substring, then description; Up/Down move the selection while the entry keeps focus.

### S18 Today right column is a long list, the plan's homework appears twice  [P3] [M]
- Where: learnapp.py:779-845, plan rows (kind `homework`) and the "homework" panel show the same items.
- Fix: when the plan has homework blocks, shrink the homework panel to a count + "all"; move "reviews ahead" and "weakest" into one panel below the plan; the first screen at 800 px then shows plan and tests without scrolling.

## Features

### S19 Review: undo only goes back one grade  [P3] [S]
- Where: learnapp.py:1399, 1406-1412 (`last_rated` is one tuple).
- Fix: keep a stack `self.rated` of (id, g, time); `u` pops it; `learn unrate` already names the line, so no engine change. If `unrate` fails the session counters are decremented already (learnapp.py:1410-1411): decrement in the callback.

### S20 Mock interview and long answers should survive closing  [P3] [M]
- Covered by S7 (resume file for the interview); same for the Tutor chat: `chat_log` is not kept after closing although the Claude session id exists (`learn chat` resumes sessions): save `{where, mode, sid, log}` per topic to `~/.cache/learn/tutor.json` and restore it when the topic is picked.

## Second pass (real input, `sandbox` fixed)

- S6 CONFIRMED: Space, 3, Space, 3 typed with the default 0.1 s gap grade only the first card ("1 done"); the second Space arrives while `rv_busy`, the second 3 hits an unrevealed card. Review logged one line, not two.
- S7 CONFIRMED and extended: on Review, Ctrl+K then Escape closes only the popup, the next Escape closes the whole window. In Planner > Goals, adding a goal with Enter rebuilds the page (`load_planner` -> `fill_planner`), focus is gone, so the next Escape closes the window (reproduced, window gone). Escape inside the "+ lesson" popover closes only the popover (fine).
- Undo (u) after a grade: log gets `{"undo": t}`, same card returns (fine, as before).

### S21 Focus is not set after switching pages or opening forms  [P3] [S]
- Where: learnapp.py:532-543 (`show_page`), 1132-1200 (`lesson_button`), 2063 (`cb_q`), 1327 (Library `lb_q`), learnplanner.py:320-350 (goals form).
- Evidence: REPRODUCED. Ctrl+8 then typing "Frage 1": nothing appears, the search stays empty (focus is nowhere, typed keys vanish). Opening "+ lesson" and typing: text lost, the text view has no focus (click needed). Review/typed cards do grab focus (good). The "+ card" popover does (`pop.connect("show", ...grab_focus)`).
- Fix: `show_page` calls `grab_focus` on a per-page entry (Cards `cb_q`, Library `lb_q`, Write text, Tutor `c_entry`, Planner goal amount); the lesson popover `pop.connect("show", lambda *_: tv.grab_focus())`; after `fill_planner` restore focus to the field that had it.

### S22 Stats and Planner pages are 12 px wider than the rest  [P3] [S]
- Evidence: REPRODUCED (screenshots at 1280): Stats tab row, dropdown and panels end at x=1255, Today/Practice end at x=1244/1253. Cause: those pages' bars have no scrollbar gutter; align with Today (`scrolled(...)` overlay scrollbars or same margin).

Also checked with real input: typing in the "+ lesson" text view survives the 15 s Today poll (rows are not rebuilt when the data is equal); Stats tabs Subjects, School work, Quant, Memory, Errors, Activity, Report render with empty data without errors; Report with no Claude login ends in the status line "no report: claude failed: Not logged in" (fine).

## Checked and fine
- Review keyboard: Space, j k l confidence, 1-4, Enter takes the suggested grade, typed cards (focus in entry, accents and case "almost"), u undo (log shows a `{"undo": t}` line, the same card comes back, "0 done" restored), double press does not grade twice (`rv_busy`).
- Switching the space (All/School/Quant) on Review, Practice, Planner, Stats, Books, Cards in quick succession: no exception, answers of the other space are dropped (`json_async`, `asked` tuples).
- Claude failure ("Not logged in") on Write (message in the feedback panel, text kept), Practice (try again, answer kept in `given`), mock interview (text put back); Stats report and Planner kit use `step_async`/`learn_async` failure paths (read, not run).
- Corrupt/foreign review lines (`{garbage`) and a broken `fsrs.json` do not break `learn json next`.
- Window start with real engine: Window() 0.06 s, import 0.19 s, first dashboard fill at 1.4 s (3000 cards).
- `learn test add` rejects an impossible date (2027-02-30); goals form validates "how many".

## Not tested
- Tab order only glanced at (no defect seen); drag/hover not exercised; Stats tabs with real data volume not looked at.
- Books, reader, tables, ABA, Matura, eduvidual courses, Untis (other agent), Topics page (read only), image cards editor, Stats tabs other than Overview (rendered once, code read), charts tooltips, Today "+ lesson" (needs Claude), kit/prepare flow, exam mock (needs Claude), real DST/05:00 boundary.
