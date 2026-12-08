# day (day manager) audit

Sandbox: headless sway, 1400x900, copy of the real home. Mouse clicks do not reach GTK in the sandbox (the seat has no pointer), so interactions were driven through `day ...`, `day save plan` JSON (exactly what the window sends) and by calling `sessions.py` functions; pages were rendered with `day-app <page>`. Clock in the sandbox was 23:09.

## Bugs

### D1 Editing or deleting the running session wedges the runner, and every reminder and nudge with it  [P1 wrong result, stuck state] [S]
- Where: config/day/sessions.py `edit()` (l.~160), `remove()`, `mark()` (find() raises), `stop()`, `tick()`; config/apps/dayplan.py `edit_session()` (Save and delete are offered for a running session)
- Evidence: REPRODUCED (also with real clicks: Plan > click the running "focus" cell > change start > Enter; the Plan list then shows a new todo session while `run` still points at the old id). `day session start 10 2026-12-08`, then `{"op":"edit","id":10,...,"start":"23:35",...}` through `day save plan` (a time change gives a new id, the old one is deleted). Plan list shows the old session gone, `run` still points at id 10 (bar keeps showing "● mathe"). Set run.started 1000 s back and run `P.stop()`: `ValueError('no session 999')`, `run` stays set. After `run.end` has passed `P.tick()` raises the same error on every call. `day session start ...` then answers "ghost still runs: day session stop", and stop fails too. Only editing plan.json by hand frees it. Because the run block is the first thing in `tick()`, reminders and session nudges (all later in the function) never run again; the watcher only logs "day: plan: no session N" every 30 s.
- Fix: (1) `mark()` must ignore a vanished session (`s = next(..., None); if s: ...`) and `stop()`/`tick()` clear `d["run"]` before marking; (2) `remove()`/`edit()`: if `d["run"]` has that id, either refuse ("it is running: stop it first") or clear the run; (3) in the window hide Save/delete for `item["state"] == "running"`. Add a case to `check.py`.

### D2 "5h", "6h" ... are read as a clock time, so `remind 5h tea` fires at 05:00 tomorrow  [P2 wrong result] [S]
- Where: config/day/sessions.py `parse()`: the time regex `\d{1,2}h(\d\d)?` with `not (low.endswith("h") and int(low[:-1]) < 5)` is tried before the duration regexes
- Evidence: REPRODUCED. `day remind 5h tea` -> "reminder 2026-12-09 05:00 : tea". `day add "mathe 5h 16:00"` -> session at 05:00 with topic "16:00". Also `day add mathe 9h` -> 09:00 not 9 hours. Hours 1h-4h work only because of the `< 5` guard.
- Fix: for a reminder treat `Nh`/`Nm` as relative durations (no clock reading of a bare `Nh`), for a session accept `NhMM` only with minutes (`17h30`) or `HH:MM`; a bare `5h` is a duration. Second time token ("mathe 5h 16:00") should be an error, not the topic.

### D3 `day session start <subject> <minutes>` (the documented form) crashes  [P2] [S]
- Where: config/day/day.py `session_cmd()`: `sid = int(args[1]) if len(args) > 2 else None`
- Evidence: REPRODUCED. `day session start mathe 25` -> "day: invalid literal for int() with base 10: 'mathe'". `bin/day` header and the code below it (`if sid is None and len(args) > 1: P.start(subject=args[1], minutes=int(args[2]))`) are written for exactly this call, but sid is computed first.
- Fix: parse sid/date only for the notification forms: `sid = int(args[1]) if what != "start" and len(args) > 2`, and for `start` decide by `args[1].isdigit() and len(args) > 2 and "-" in args[2]`.

### D4 Starting a focus session between 00:00 and 04:59 records it at 05:MM  [P3] [S]
- Where: config/day/sessions.py `start()`: `clock(f"{max(now.hour, 5)}:{now.minute:02d}")`
- Evidence: REPRODUCED. `P.start(None, None, "", 25, now=02:30)` -> date 2026-12-07, start "05:30" (visible in the Plan page as "focus 05:30" on Monday). A session never started at 05:30.
- Fix: use `now.hour` and let the day belong to `day_of(now)`; widen `clock()` for stored starts, or clamp to 23:59 for the evening instead (the day runs 05:00-05:00, so 02:30 is 26:30 of yesterday; either allow it or store the real minute-of-day offset).

### D5 Weekly series: changing minutes/subject "from here on" rewrites past weeks  [P2 wrong result] [M]
- Where: config/day/sessions.py `edit()`, the "same one still" branch (`s.update(subject=..., topic=..., min=...)`)
- Evidence: REPRODUCED. Series started 2026-12-01, week 1 done (30 min, rated good). Edit the 12-15 occurrence, only minutes 30->90, same time, still weekly: the 12-08 occurrence (already done) now reads 90 min, and the Week page for 12-01 shows planned 90 / done 90 instead of 30. Changing the time instead goes through remove(later=True) and starts a new series correctly, so the two ways of editing behave differently.
- Fix: in that branch, when `date != s["date"]` and the session repeats, end the old series at `date` (`until`) and `add()` a new weekly one from `date`; only when `date == s["date"]` update in place.

### D6 Unticking "every week" on a weekly session does not end the series  [P3] [S]
- Where: sessions.py `edit()` (`if s["repeat"] and not repeat: remove(d, sid, date)`), dayplan.py `edit_session()` (single checkbox, no scope)
- Evidence: CODE + REPRODUCED in `edit()`: the weekly one is skipped on that date and a once-session is added, the series continues next week. The form says nothing about it; a user who unticks "every week" expects the repetition to stop. Likewise a day/time change of a weekly session moves the whole series "from here on" with no way to say "only this one" (only delete offers both).
- Fix: in the editor, when the session is weekly, show two buttons "Save this one" / "Save from here on" (and "ends the series" label for the unticked box), mapping to the existing `later` flag.

### D7 A session wrongly marked done or skipped cannot be set back  [P2] [S]
- Where: config/apps/dayplan.py `edit_session()` (`if item["state"] == "todo":` guards skip/done/start), daynow.py `today_row()` (✓ sits right next to ▷, no confirmation), day.py `save_plan()` has no reopen op
- Evidence: CODE. After a misclick on ✓ or "skip" the row only shows "skipped"/rating text; the editor offers only delete and Save. The only way back is delete + re-add (a weekly one: lose the series history).
- Fix: op `reopen` (`P.mark(..., state="todo")` and drop `rating`), a "back to todo" button in the editor for done/skipped, and make the row label on Now clickable.

### D8 Nothing confirms a quick-entry line; items for other days vanish silently  [P2] [S]
- Where: config/apps/dayapp.py `save()`/`plan()` ignore stdout; daynow.py quick entry; day.py `quick()` already returns the sentence ("mathe on 2026-12-11 at 17:30, 45 min")
- Evidence: CODE. `day save plan {"op":"quick",...}` returns the result on stdout; `Window.save.done` never reads it and `load()` wipes the status label. Typing `mathe fri 16:00` on Now makes the line empty and nothing else changes (Friday is not on the page). Also the reminder/habit/task cases give no sign (a task is not shown anywhere on Now).
- Fix: `save()` returns the process stdout to `then`; after the reload `self.status.set_text(out)` for op quick (set it after `load()` finished, `load` clears it).

### D9 The watcher exits for good after one sway IPC hiccup or a dead swayidle  [P2] [S]
- Where: config/day/day.py `watch()`: `except OSError: break` around `H.windows()` and `if not said: break  # swayidle ended: so did sway`; hours.py `windows()` has a 5 s socket timeout (TimeoutError is an OSError)
- Evidence: CODE. One slow answer from sway (suspend/resume, load) or swayidle being killed ends `day watch`; sway starts it once (startup.conf `exec day watch`), so no reminders, session nudges, break nudges, wind-down, morning/evening pages or time counting until the next login. Nothing reports it (`hub health` does not check it).
- Fix: count consecutive failures (break after e.g. 6 in a row, 30 s), restart swayidle when it ends instead of leaving, and let `hub health`/`upd` say "day watch is not running" (`W.watcher()` already finds it).

### D10 Weekday abbreviations are eaten out of free text  [P3] [S]
- Where: sessions.py `when()`/`WEEKDAYS` (`mo mi do fr sa so`, plus `mon wed sun sat`), `parse()`
- Evidence: REPRODUCED. `englisch 17:30 so wie immer` -> date Sunday, topic "wie immer" (the "so" is gone). A topic containing "do", "mi" or "sat" does the same. `mathe 16:00 kapitel 3` fails with "5 to 480 minutes" because the first bare number is the length.
- Fix: accept the two-letter forms only before the time word, or only when no other date word was found and the word is the first or second token; take a bare number as minutes only when it comes right after the time or before it directly, otherwise part of the topic.

### D11 Edit of a done/rated once-session through the form loses its state; move clears marks  [P3] [S]
- Where: sessions.py `edit()` (any change of time makes a new id and `remove(d, sid)`), `move()` (`marks={}`)
- Evidence: CODE + REPRODUCED in D1 test (edit gave a new id 12 with state todo). A session already done that is moved by an hour loses done/rating and (D1) the running link.
- Fix: for once-sessions `edit()` should `s.update(...)` in place and keep the id (the "new session then remove" dance is only needed for weekly splitting).

## Efficiency

### D12 The Now page costs ~0.5 s of CPU every minute while open, even when hidden  [P3] [S]
- Where: config/apps/dayapp.py `refresh_now()` (every 60 s, `load(quiet=True)` rebuilds the whole page); day.py `now_page()` -> `study()` -> `learn json today`
- Evidence: measured in the sandbox: `day json now` 0.54 s, `day json plan` 0.57 s, `day json week` 0.50 s, `day json morning` 0.53 s, `day json suggest` 0.81 s; parts: `learn json today` 0.45 s, `learn json planner` 0.55 s, `khal list` 0.26 s (called 7 times in parallel for the Plan page), `learn json homework` 0.11 s. The first call after boot took 2.2 s. The quiet refresh also grabs the keyboard focus again (`quick.grab_focus()` at the end of `fill_now`) and drops the scroll/focus of whatever the user was on.
- Fix: refresh only when `self.is_active()` and the page is visible; offer `day json card` (card, habits, timeline; no learn calls) for the minute refresh; on the Plan page use a single `khal list monday sunday` (parse by date) instead of seven calls; do not call `grab_focus` on a quiet reload.

## UI

### D13 "plan my day" twice, big gap in Three Things, lower part empty  [P3] [S]
- Where: daynow.py `card_buttons()` (idle card has a "Plan my day" button) and `fill_now()` (`left.append(button("plan my day"...))`); `line()` in dayapp.py (`w.set_width_chars(9)` for every first column)
- Evidence: REPRODUCED (screenshots 1000x720 and fullscreen 1400x900). Both buttons shown when the card is "free"/"done". In THREE THINGS the glyph "○"/"✓" sits in a 9-character column, so text starts 75 px to the right of the circle; the same helper is right for dates ("13 days") and wrong here. At 1400x900 the content ends at y=675, 25 % empty; the right column ends at y=510 (half empty), the left one is longer.
- Fix: drop the list button when the card already has it (or the card one when sessions exist); give `line()` a `width=` parameter (2 for the glyph); use the free space: put tomorrow's sessions/lessons ("TOMORROW") and today's tasks under the right column, and make the habit and OPEN rows smaller (habit remove button is a full-size button next to the checkbox, the OPEN row and mode row take 100 px for something two clicks away).

### D14 Window cannot be narrower than ~900 px; title is cut off  [P2] [S]
- Where: dayapp.py `Gtk.StackSwitcher` (six equal-width buttons) + title label; dayplan.py seven columns
- Evidence: REPRODUCED. `swaymsg resize set width 640` leaves the window about 904 px wide (it spills over the screen edge instead). At 1000 px the headline is already "TUESDAY, 8 DECEMB…" / "TUESDAY, 8 DECEMBER   what …" / "close…" (the page hint, e.g. "what matters today?", "close the day", is cut off).
- Fix: shorter tab labels or put the switcher on a second row below ~900 px (`Gtk.ScrolledWindow` hscroll or `set_homogeneous(False)`), move the hint into the page body (`heading()` gets only the date).

### D15 "late" on a session means "runs into the wind-down", reads as "overdue"  [P3] [S]
- Where: daynow.py `today_row()` (`label("late", "down")`), dayplan.py `cell()` (red start time)
- Evidence: REPRODUCED (23:35 and 23:40 rows show a red "late" next to a play button, as if missed). The tooltip that explains it exists only in the Plan page.
- Fix: label "past 22:30" (the bedtime) in warn colour; and show missed sessions (today, end passed, still todo) as "missed" with a button "tomorrow" (the CLI already has `day session tomorrow`).

### D16 Reminders: one click on a Plan cell deletes the reminder, a daily one for good  [P2] [S]
- Where: dayplan.py `cell()` (kind reminder: click -> `unremind`), daynow.py `today_row()` (✕ immediately)
- Evidence: REPRODUCED with real input (second pass): one click on the Wed "23:50 Zaehne" cell of a daily reminder removed the whole series (reminders list empty afterwards), no confirmation. Sessions open an editor on click, reminders are removed at once (also `daily`/`weekly` series, with no undo, tooltip is the only warning); a stray click in the week grid destroys a series. Habits: ✕ next to the checkbox removes a habit the same way.
- Fix: a reminder cell opens the editor strip with "delete" (for a series "delete this one" via a `skip` list like sessions, "delete all"), show the repeat in the cell ("⟳" like sessions); same for the habit ✕ (confirm in the editor strip or put it behind a right click).

### D17 Plan grid: all-day events look like timed ones; no way to scan a week's load  [P3] [S]
- Where: dayplan.py `fill_plan()` / `timeline()` in daynow.py (all-day events have `start ""`, drawn as "an all-day event" in the same orange as "14:00 an event")
- Evidence: REPRODUCED in the screenshot: "an all-day event" repeats in every column at the same place. Session cells show the topic only through an ellipsis (narrow()), and the column cannot show more than the subject at 1000 px.
- Fix: draw all-day events as a thin banner row on top of the column in dim colour with "all day" only once per spanning event; show `topic` on a second line in the cell (wrap=2 lines) or at least in the tooltip (already).

### D18 Rating prompt cannot be dismissed  [P3] [S]
- Where: day.py `now_page()` (`asking`), daynow.py `fill_now()` (good/ok/hard row)
- Evidence: CODE. Any session marked done (the ✓ button, "done" in the editor) without a rating gets "How did X go?" on every load of Now for the rest of the day.
- Fix: add a "–" button which marks `rating: "-"` (counted nowhere), or ask only for sessions that ran through the runner (`mark.state == "done"` and `mark.ran`).

### D19 Keyboard: no page shortcuts, unlike learn and bkmarker  [P3] [S]
- Where: config/apps/dayapp.py (only `close_on_escape`)
- Evidence: CODE (grep: no EventControllerKey in dayapp/daynow/dayplan; learn shows ^1..^0 in its sidebar, bkmarker has `on_key`). In a keyboard-driven setup the only way to leave "Now" is the mouse or Tab through six buttons.
- Fix: Ctrl+1..6 (or Alt+Left/Right) for the pages, `/` or `q` focus the quick line, Ctrl+Enter = primary button of the page; list them in the stack switcher tooltips and in the GUIDE.

## Features

### D20 Tick off the three things on the Now page  [P2] [S]
- Where: daynow.py `fill_now()` (THREE THINGS are read-only, "○"); there is only `save_evening` that can run `task done`
- Evidence: CODE. The day's main goal can be completed only in the evening close or with `task <id> done`.
- Fix: `line()` becomes a `Gtk.CheckButton`; new op `pick-done` in `save_plan()` -> `day.task(uuid, "done")` + `refresh()`; the card could then say "2 of 3 done" and switch to "Free until ..." text.

### D21 Evening page ignores sessions and habits; "missed" is only a notification  [P3] [M]
- Where: day.py `evening()`, dayapp.py `fill_evening()`
- Evidence: CODE. The evening shows picks, time, inbox and a line; the day's sessions (done/rated/missed) and unticked habits, which the Week page reports later, are not there. `day session tomorrow` (move missed) exists only as a notification button at 18:00.
- Fix: add a "SESSIONS" block (state + rating per session, "move missed to tomorrow" using `P.move`) and a habits row with checkboxes (`tick`), both from `day json now`'s data.

### D22 Wind-down time follows the weekday only, not tomorrow's lessons  [P3] [M]
- Where: config/day/wind.py `night()` (Friday and Saturday get the late time)
- Evidence: CODE. Sunday night before a free Monday, holiday weeks and Saturday before a school day are still treated by weekday. `P.lessons(date)` already gives the next day's lessons from the WebUntis cache.
- Fix: in `night()`: if the next calendar day has no non-cancelled lesson in `school.CACHE` use the late time, else the school time; keep the explicit weekday rule as the fallback when the cache is empty.

### D23 Web time is almost all "other" although the sites are known  [P3] [M]
- Where: hours.py `classify()` (only the window title is matched), screen.py `page()` (domain of the focused tab)
- Evidence: REPRODUCED on the Time page: most of the day is "web  other"; the SCREEN TIME part knows the domains. The same label is shown twice with different category (one project as code and as study) without saying why.
- Fix: in `day watch` pass the domain from `screen.page(title, tabs)` into `classify` as a second matching text (rules line `study web  digi4school|...` then matches domains too), so `youtube.com`/`github.com` tabs with ordinary titles are counted; in the UI "WHAT IT WAS" put the category next to the name instead of at the far right (a 900 px gap) and fold equal names.

## Second pass with real input (clicks, keys, scroll)

### D24 Escape inside an entry closes the whole window and throws the typed text away  [P2] [S]
- Where: hubgtk.py `close_on_escape()` (bubble-phase key controller on the window; GtkEntry does not consume Escape), dayapp.py
- Evidence: REPRODUCED. Plan > `+`, type "ab" into subject, Escape: window gone, nothing asked. The same applies to the quick line on Now, the three Morning entries and the Evening line (draft lost). Escape inside the DropDown popover only closes the popover (window stayed): correct.
- Fix: in the day window, Escape first clears a non-empty focused entry (or closes the editor strip), and closes the window only when nothing is in progress; or skip closing while any entry holds text.

Confirmed fine with real input: `+` opens the editor strip below the grid (it shrinks the grid, still readable at 1000x720); clicking a session fills it and Enter in subject/topic/start saves; Plan/Now/Morning/Evening pages switch cleanly; typing in the Now quick line survives the 60 s refresh (refresh is skipped while the line has text; only an empty line is rebuilt and refocused, as in D12); a double click on "Focus 25 min" starts exactly one session (the window goes insensitive during the save, the second click is lost); Morning save (text with a leading space trimmed, new task created with +next, picks stored, window closes); Evening save (done/tomorrow/later per pick -> note `~/doc/notes/daily/<day>.md` with `[x]`/`(later)`/`(tomorrow)`, inbox line moved to the note and removed from the inbox file, `+next` removed only for "later", line and closed time stored). The status line shows save errors under the page.
Week plan across DST (2027-03-28, 2026-10-25): weekly sessions and Monday-based weeks use dates only, correct; day_of() right around the change. Only nit: `remind 90m` on a naive clock at 01:30 on the spring night lands at 03:00 (30 real minutes), one night a year, not worth fixing.

## Checked and fine
- `day test` passes; ruff and shellcheck clean for the day files.
- plan.json writes are atomic and locked (`change()`, flock); a corrupt file is never overwritten; `day json` shows the error in the window.
- Umlauts and "|" in quick lines, reminders and notifications survive (umlauts).
- Day boundary (05:00) for `parse()` dates and relative reminders (`remind 20m` across midnight) is right; the 02:30 case is only D4.
- Watcher cost: `day watch` 0.3 % CPU, 19 MB RSS; per sample about 25 ms (terminal_programs 12 ms over 477 processes, players 6 ms, tmux 2 ms, tab file 28 ms only when it changes).
- Wind-down commands (`at`, `later`, `skip`, bad input) behave and refuse times between 05:00 and 17:59 with a clear message.
- Week/habit streak logic; weekly skip/until; "delete from here on" at the first occurrence removes the series.
- Page switching by `day-app <page>` into the open window works; stale async loads of another page are dropped.

## Not tested
- (first pass only; real input was done in the second pass above) Tab order was not examined in detail.
- Notification buttons (no notification daemon in the sandbox), `systemctl suspend` of "Close and sleep", the focus block (`sudo`), taskwarrior writes of the morning/evening save beyond reading code.
- Umlaut dots are faint in the real UI too (handled by another agent).
- DST nights (sessions only live 05:00-23:59), real WebUntis lessons, long-running memory of the watcher.
