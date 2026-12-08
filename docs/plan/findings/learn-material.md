# lma: material half of learn-app (Books, reader, data, ABA, Matura, courses, Untis, learnmd, learnview)


## Bugs

### M1 Reader forgets where you were: opening a PDF always starts at page 1 and overwrites the saved page  [P1 data loss, resume broken] [S]
- Where: config/apps/learnread.py:228-241 (`rd_open.done`), 331-350 (`rd_at`), learnview.py:125-134 (`PdfView.open`)
- Evidence: REPRODUCED. ABA > Read. Open 01 (typed 10 + Enter: saved page 11, list says 16 %), then open 05 (list said 85 %): it opens at page 1, list changes to "4 %", aba.json now has "page": 1 for it; going back to 01 opens page 1 as well (list 16 % still stale, file says 1).
- Cause: `said = self.ab["reading"].get(i)` is the same dict `rd_at` mutates. `PdfView.open()` calls `v.set_value(0)` -> `moved()` -> `on_page(1)` -> `rd_at(1)` does `r.update(page=1)` on that dict (and saves 1.5 s later), so `goto(page or said.get("page") or 1)` reads page 1.
- Fix: in `done` read `want = page or said.get("page") or 1` BEFORE `rd_view.open`, and ignore `on_page` while opening (flag `self.rd_opening`, cleared after `goto`); then `rd_at` only saves real moves.

### M2 Two `learn book page` processes for the same page collide on the temp file: error in status bar, page does not load  [P2] [S]
- Where: config/learn/books.py:~444-449 (`png + ".tmp.png"`, `svg + ".tmp"`, fixed names), caller learnbooks.py:951-953 (prefetch of the next page with `Gio.Subprocess.new`) and `book_page`
- Evidence: REPRODUCED. Books, 12 x Right in quick succession: status line shows "FileNotFoundError: ... 66.png.tmp.png -> .../66.png" (one process renames the shared tmp file, the other's os.replace fails).
- Fix: tmp names with `os.getpid()` (as tables.py does), or a per-page lock file; in the window keep a set of pages being prefetched and do not start a prefetch for a page already requested; kill/skip prefetches when the user turns again.

### M3 Reader search stops silently at 200 hits and says "200 pages"; later documents never appear  [P2] [S]
- Where: config/learn/pdfs.py:116-131 (`most=200`), learnread.py:159-163
- Evidence: REPRODUCED. Search a common word in the ABA literature: label "200 pages", all hits are in document 01 (and the first of 7 PDFs); `pdfs.search` returned exactly 200.
- Fix: collect per document (e.g. max 20 per PDF, all PDFs), return a count per document; label "N pages in M documents (first 20 each)"; the document header becomes a button that opens it at the first hit.

### M4 Search result snippets are cut off at the panel edge instead of wrapping  [P3] [S]
- Where: learnread.py:170-176 (`label(around, "dim", wrap=True)` inside a button in a 250 px `fixed` box)
- Evidence: REPRODUCED (screenshot): the first result ends mid-word, the hit word itself is often out of view.
- Fix: `set_max_width_chars(30)`, `set_wrap_mode(WORD_CHAR)`, `set_lines(3)` + ellipsize; start the snippet at the hit (it starts 70 characters before it, which uses the visible width); bold the hit with markup.

### M5 Every mark change blocks the window: `subprocess.run(learn book mark)` on the main thread  [P2] [M]
- Where: learnbooks.py:1189-1209 `save_kind` (also `clear_claude` 1233 per page); eraser path `erase_at` 1833-1849 called on every drag-update
- Evidence: CODE + measured: `learn book mark` = 0.155 s each. A stroke blocks 0.15 s; dragging the eraser over 6 strokes freezes about 1 s and creates 6 undo steps and 6 processes.
- Fix: keep the in-memory change at once, write through one background writer (queue, coalesce: only the last write per page and kind), finish the eraser drag as ONE undo step (`keep_undo` at drag begin, `save_kind(..., undo=False)` at drag end).

### M6 Eraser cannot erase a box (and long straight strokes) unless it touches a corner  [P2] [S]
- Where: learnbooks.py:1837 (`any(abs(px_-x)<r and abs(py_-y)<r for ... parse_path(...))`), `box_of` 1717 (5 vertices only)
- Evidence: CODE. Hit test compares with path vertices only; a box edge has none in between, a pen stroke has points at least 1.2 units apart so it is fine, but boxes are not. Not tested live (see "Not tested").
- Fix: test distance to the segments (point to segment), or add intermediate points in `box_of`.

### M7 Matura "draw" box is not tied to the plan  [P3] [S]
- Where: learnmatura.py:62, 388-407 (`mt_draw = (18, 12)`, SpinButtons independent of the chosen subject)
- Evidence: CODE. n can be 4..18 and k up to 18 although k > n makes no sense; the numbers do not come from the oral subject (8-18 topics, "I know" could come from mastery of the subject).
- Fix: clamp k to n, offer a subject dropdown that fills n from `subjects[s].topics` and k from its mastery. (Probability formula 1 - m(m-1)/(n(n-1)) checked: 18/12 gives 90 %, correct.)

## Efficiency

### M8 Turning to an uncached spread costs two page renders in a row (about 3.6 s)  [P2] [M]
- Where: learnbooks.py:900-911 (`book_page.got` asks for the partner page only after the first returned)
- Evidence: measured: `learn book page` for a page whose PNG is missing takes 1.2 s (SVG cached) up to 1.8 s with density 192 (`magick` calls inkscape); cached 0.15 s (Python start 0.02 s + the command). Spread = two sequential calls, plus the PNG decode (1688x2250, 15 MB pixbuf) on the main thread in `show_pages` (917).
- Fix: once `bk["parity"]` is known, start both requests at the same time (pair() needs only n and pages); decode `Pixbuf.new_from_file_async`/in the thread; lower density to 150 (0.86 s, still sharp at fit-width) or render with rsvg; prefetch both partners of the next spread.

### M9 `learn json topics` (0.23 s) runs on the main thread in several places  [P3] [S]
- Where: learnedu.py:243 (every `ed_fill_right` without a search = every course click, and on clearing the search) and 324 (`ed_mine`), learnuntis.py:171 (`un_names` popover), learnplanner.py:292
- Evidence: measured 0.23 s each (Python start + engine).
- Fix: `L.subjects()` result comes with `load_courses` (`learn json courses` can add `mine`), or cache it for the window (`learnkit`) and refresh on page load.

### M10 TableView keeps every fetched chunk: 155 MB after scrolling a 63k x 69 table  [P3] [S]
- Where: learnview.py:386-409 (`self.chunks` grows until `fresh()`), `step()` 538-553 scans all chunks per key press
- Evidence: measured: all 315 chunks of a big CSV (62,980 rows) = 4.4 s and RSS 23 -> 155 MB. Opening: first build of that CSV (11 MB zip) 3.7 s, a big xlsx (8.7k rows x 81 columns) 3.3 s, later opens 0.02 s; searching "debt" 0.28 s on the 63k table, deep sort chunk 0.19 s (no index): fine.
- Fix: keep at most ~12 chunks (OrderedDict, as PdfView does with pictures); `step()` use `self.cell` row index kept as attribute instead of scanning.

### M11 PdfView.word() scans all words of the page for every mouse move  [P3] [S]
- Where: learnview.py:296-303 (called from `hover` 354 for each motion event, and from `pull`)
- Evidence: CODE. Pages have 200-800 words (measured 92-242 on the test PDFs): fine now, but a dense table page (3000 words) would make hover sluggish.
- Fix: only when the pointer moved by >= 3 px, or bisect by line first (words are in reading order with a `line` index).

## UI

### M12 The content is squeezed by two side panels; pages and tables are unreadably small by default  [P2] [M]
- Where: learnread.py:70, 102 (250 px list + 320 px panel, both on), learndata.py:77, 94 (230 + 330), learnbooks.py (Contents panel open when a book opens: `bk["ui"]["left"]`), `rd_show_sel` forces the right panel open again (`rd_more.set_active(True)`)
- Evidence: REPRODUCED at 1280x800: Read leaves 340 px for a letter page (text about 4 px high); Data shows 3 of 5 columns of a small CSV; Books fit-width with Contents open: pages 320 px tall of 700 available (after Ctrl+B they fill the window and are perfectly readable).
- Fix: when a document/table/book opens, collapse the file list (the ☰ button stays); remember the choice per page; in Books open with the panel hidden and show it on Ctrl+B / hover edge.

### M13 Empty states show controls that do nothing  [P3] [S]
- Where: learnread.py:42-51 (empty page entry, "of ", ‹ › − fit + ☾ before a document is chosen), learndata.py:53-57 (`to verify` button, search box, Row/Column/Chart/About tabs with no table)
- Evidence: REPRODUCED (screenshots). Fix: hide `rd_pages`, `tb_verify`, search and tabs until something is open.

### M14 Page is clipped 40 px above the window bottom; window is taller than the screen  [P2] [S] (frame agent's area, seen on all my pages)
- Where: window height 808 reported by `vt win` for a 1280x800 output; content ends at y 760 (status strip), e.g. the Data file list is cut in the middle of an item at 760, Matura Dates last card cut.
- Evidence: REPRODUCED (screenshots). Fix: give the window a smaller default/min height; let the status line overlay or collapse when empty.

### M15 Column panel "most often" is meaningless for unique values  [P3] [S]
- Where: learndata.py:288 (`d["kinds"] < 0.7*d["n"] or not d["numbers"]`)
- Evidence: REPRODUCED: column "date" of a small CSV (57 distinct of 57): 12 bars all with 1, sorted by date.
- Fix: show it only when `kinds < 0.5 * n` and at least one value repeats; for date-like text columns show min/max instead.

### M16 Cached eduvidual courses are hidden when sign-in is needed  [P3] [S]
- Where: learnedu.py:172-176 (`not e["on"] or e["again"]` -> only the sign-in form)
- Evidence: CODE + sandbox: `learn json courses` returns 12 cached courses with `{"on": False}`; the page shows only the form (screenshot). Same for Untis (`un_head` does it better: it shows the old week with the sign-in form on top).
- Fix: show the form as a banner on top of the cached courses/files (files already fetched open offline) like Untis does.

## Features

### M17 Text search inside a school book  [P3 value] [M]
- Where: new in learnbooks.py (left panel tab "Find"), engine side: the pages' SVG text boxes are already cached per page (`<n>.svg`), `learn follow`/`evidence` already read them.
- Evidence: Books has only "Find a book" (bk_filter) and the contents; the PDF reader has a search over all documents. For tests the user wants "where is Differentialquotient defined". Fix: `learn book find <book> <words> --json` over cached SVG text (only pages already fetched, say so), results list like the reader's, click goes to the page and marks the hit.

## Checked and fine
- ABA overview/steps/Matura Choose/Subjects/Dates/Marks render and the numbers are right (days left, weekdays, draw 18/12 = 90 %).
- PDF engine speed: sizes 0.01-0.06 s, page picture 0.16-0.59 s (14 MB tl2.pdf 0.59 s), words 0.01-0.03 s, search across 7 PDFs 0.04 s cached; memory of the window 340-370 MB after 12 page turns (no growth).
- Page jump from search result, highlight of hit words, page number as printed (offset), zoom/fit buttons, Ctrl+B panel toggle, Edit/Read switching.
- Tables: sort cycle asc/desc/none, 63k-row sort/search 0.2-0.3 s, "reading it... (a big one: the first time takes a few seconds)" is shown; the column panel numbers.
- learnmd: nested `<a>` is accepted by GtkLabel; pandoc 0.02-0.09 s for the notes in the folder (runs on the main thread, ok at this size; a 400 kB note would block 1+ s).
- Untis/edu pages without login: sign-in form shown, no crash; week logic (weekend shows next week) correct by reading.

## Not tested
- Drawing/dragging (pen, box, eraser, moving notes, text selection in the reader, column-edge resize): the sandbox drag (swaymsg cursor press + moves) did not produce strokes; only code reading (M5, M6).
- Sync failure display and Release/Resume (not run: it would reach the real account).
- Untis week grid and eduvidual course view with real data (sign-in missing: form only).
- Correctness of the Matura rule texts (3+3 or 4+2 with an ABA) against the law: not verifiable here.
- Escape/focus behaviour of the item editor popover, undo (Ctrl+Z) across page turns (code: `show_pages` clears the undo list on every turn, so an accidental erase cannot be undone after turning).
