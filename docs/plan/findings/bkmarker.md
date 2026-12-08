# bkm: link library (config/bkmarker, bkmarker-app, seek)
Sandbox library: 542 links, 8.5 MB, 540 vectors. Findings that depend on keys/focus were re-checked with real input with real input.

## Bugs

### B1 Videos grid: Up/Down skips videos  [P2 wrong result] [S]
- Where: config/apps/bkmarkerlist.py:194 `columns()` (used by `move`, `browse_key`)
- Evidence: REPRODUCED with real keys. 8 videos, window 1320 wide: the grid draws ONE column (children at x=0, 441 px wide), but `columns()` returns `441 // 214 = 2`. Focus on "Video number 5", press Down: selection jumps to "Video number 3", number 4 is skipped. With 3+ videos Down/Up always skip every other one (Left/Right step 1 is fine).
- Fix: compute columns from the real layout, e.g. count the `gv` children whose y equals the first child's y, or give the items a fixed width that matches `214` (video_factory sets size_request 200 but the child stretches).

### B2 Ctrl+Z ignores typed title/tags/notes, and so does the tags box on Sort  [P2] [S]
- Where: bkmarkerlist.py:465 `flush()` (calls `store.edit` without `remember`); bkmarkertidy.py:447 (tags entry in `sort_row`); bkmarkertidy.py:458 `accept` is fine
- Evidence: REPRODUCED. Links page, click the title field, type " QQ", click another row: saved (in the DB). Ctrl+Z: status says "nothing to take back". If an older action is on the stack, Ctrl+Z instead undoes that older, unrelated action (tested in-process: star toggle). The window's own hint text says Ctrl+Z takes back "a category, tags, a mark".
- Fix: in `flush()` call `self.remember([cur id], *now)` before `store.edit` (fields title/tags/notes are in MINE); same for the Sort row entry. After undo, `pick` the link again so the fields show the old text.

### B3 `bkmarker app <words>` loses the search  [P3] [S]
- Where: bkmarkerapp.py:404 `do_command_line` takes the first argument as the page; `go()` maps an unknown page to "home"
- Evidence: CODE. `bkmarker app nix flakes` -> page "nix" (unknown -> Home), search "flakes" typed into a Links box that is not shown. Help says `bkmarker app [page] [words]`.
- Fix: if the first argument is not in IDS, treat all arguments as words and go to "links".

### B4 "double" group by same title on one site can trash different pages  [P3] [S]
- Where: store.py:314 `duplicates()` (second key `(host, title.lower())`), bkmarkertidy.py:517 "join them all"
- Evidence: CODE. Docs/SPA sites often give many pages the same title (e.g. "Documentation - Foo", length > 11); they land in one group and "join them all" trashes all but the oldest and merges notes. Undo exists (Ctrl+Z, trash 30 days) but a single button for a guess is risky.
- Fix: "join them all" only for groups matched by `same_key`; show title-only groups separately, with the label "same title", and no bulk button.

### B5 Searching "c++", "c#", "ä" or a one-letter start returns 200 junk rows  [P3] [S]
- Where: store.py:95 `fts_words`, :99 `fts`
- Evidence: REPRODUCED (store.search): "c++" -> 200 rows (84 ms), "c#" 200, "ä" 200 (the last word is also a prefix of title/tags/url, and "c" is a word of many page bodies). While typing every first letter shows 200 rows.
- Fix: treat a last word under 2 letters as a prefix only in title/tags; for tokens with symbols ("c++") add a `LIKE` on title/tags instead of the stripped word.

### B6 Meaning search never says "nothing found"  [P3] [M]
- Where: store.py:270 (`FLOOR`, `MARGIN` relative to the best hit)
- Evidence: REPRODUCED: `bkmarker xyzzyq` prints 13 results (all "best of a bad lot"); with no word hit the window never shows "Nothing fits.".
- Fix: when the word search has 0 hits, also require the best score >= about 0.60 (measure on a few nonsense queries), else return [].

### B7 Exports lose what the user (or Claude) wrote  [P3] [S]
- Where: files.py:164 `export`
- Evidence: REPRODUCED round trip (545 links incl. umlauts, quotes, commas, newlines in notes). JSON: title/category/tags/notes/starred/later/added_at all survive, but `summary` (Claude-written), `opened`, `opened_at` are dropped although the button says "everything you wrote". HTML: starred and later are lost (expected for browsers), and a link without a title comes back with the URL as title, which stops a later read from filling in the real title (`fetched()` only fills an empty title).
- Fix: add summary, opened, opened_at to the JSON keys (and to `add()`); in the HTML export write an empty title as the URL only if the importer then ignores titles equal to the url.

## Efficiency

### E1 Sort page: `related()` for every row on each reload  [P2] [S]
- Where: bkmarkertidy.py:351 `load_sort`; store.py:303 `related`
- Evidence: MEASURED 6.5 ms per `related` at 542 links (19.5 ms for 3). Up to SHOWN=100 rows -> about 650 ms on the main thread, on every page open, every `changed()`, and every `tick` that sees a write. Rows with no hint are never cached (`if hint := ...` only stores hits), so they are recomputed each time. After importing browser bookmarks this is the normal state of the page. Cost grows with the library (each call also selects all ids for `among`).
- Fix: remember misses too (`self.so_hints[id] = ("", "")`-style set), compute hints in an idle callback in chunks of 10, and have `related` take the `among` set once.

### E2 Each search = two full list rebuilds on the main thread  [P3] [M]
- Where: bkmarkerlist.py:94 `search`, :122 `show_rows`, :154 `select` -> `pick`, :113 `got_vector`
- Evidence: MEASURED in the real window (540 rows): about 50 ms per pass (splice+bind of 42 rows 14-28 ms, `pick` 28 ms incl. `related` 13 ms, two extra `store.search` for the "also in Videos" count 15 ms). A pass runs once for words and again when the vector arrives (about 90 ms later), and `tick` repeats it every second while `bkmarker work` writes. Fine now, but grows with library size.
- Fix: in `select` skip `pick` when `cur` row dict is unchanged; compute `others` (the "n in Videos too" count) in an idle/debounced call; skip the second pass when the ids and order did not change (already partly done in `show_rows`).

### E3 Embedder and texture cache stay for the whole window life  [P3] [S]
- Where: work.py:90 `Embedder` (started by the window's `embed_loop`), bkmarkerkit.py:137 `_tex`
- Evidence: MEASURED llama-server 113 MB RSS (273% cpu spike at start), window 181 MB. `_tex` never drops decoded video thumbnails (about 230 KB each: 1000 videos is about 230 MB).
- Fix: stop the server after about 5 idle minutes (restart costs 0.3 s); keep `_tex` as an LRU of about 200.

### E4 seek: first `--inside` reads all PDFs before showing anything  [P3] [S]
- Where: seek.py:93 `pdf_texts`
- Evidence: MEASURED 3.6 s for 144 PDFs the first time, 0.13 s after. Old cached texts of edited PDFs are never deleted (name = path+mtime hash), so `~/.cache/hub/seek` only grows. `grep()` also cuts at 2000 hits in path order, so a common word only finds the first files.
- Fix: delete cache files not in `out` at the end of `pdf_texts`; sort `grep` hits by mtime before the cut.

## UI

### U1 Videos page: one wide card per row  [P3] [S]
- Where: bkmarkerkit.py:289 `video_factory`
- Evidence: shot at 1320x840: each video takes the full 440 px column (thumbnail 200 px centered, titles/meta pushed left), only 3 videos visible. Linked to B1.
- Fix: thumbnails fill the card width (about 16:9 of the cell), name under it; make the grid really use 2 columns at 440 px.

### U2 Narrow window (900 px): list only about 300 px  [P3] [S]
- Where: bkmarkerapp.py:63 (side 170+), bkmarkerlist.py:371 (detail `width_request=370`), `narrow()`
- Evidence: shot at 900x620: titles cut to 25 characters; the sidebar (200 px) and detail (370 px) keep their size, only the category column is swapped for a button.
- Fix: in `narrow()` also hide the sidebar labels (glyphs only, 56 px) and drop the detail width to about 320.

### U3 Sort page: tags and categories lists  [P3] [S]
- Where: bkmarkertidy.py:332-375 `page_sort`, `rename_button`
- Evidence: shot: the 300 px side column shows each tag as a full-width pill with an arrow (about 150 rows of 32 px, in a box of about 360 px); categories (24) are in a second scrolled box of about 330 px that cuts a row in half. Only the top 150 tags are reachable.
- Fix: compact chips (no arrow; right-click or click opens the popover), give categories their natural height, tags the rest; drop the `[:150]` or add a filter entry.

### U4 Ask page: empty top, fixed example questions  [P3] [S]
- Where: bkmarkertidy.py:25, :45
- Evidence: shot: the intro sits at the bottom with 500 px of empty space above; the three chip questions are fixed, written for one library; chips span the whole width.
- Fix: valign center for the intro; derive the example questions from the three biggest categories.

## Features

### F1 seek: link entries should match category and tags  [P3] [S]
- Where: seek.py:49 `links()` (text = "title · host")
- Evidence: CODE; fuzzel only matches the shown text, so `chess` finds links with chess in the title, not those filed under Chess.
- Fix: text = f"{title}  ·  {host}  ·  {category} {tags}" (keep it under the 130 characters `main` cuts to, category first).

### F2 Tags have no browse view  [P3] [M]
- Where: bkmarkerlist.py (detail), bkmarkerapp.py `page_home`
- Evidence: CODE/shot: categories are on Home and the Links sidebar, but a tag can only be used by typing `tag:x` or via the Sort page popover ("show").
- Fix: make the detail's tags clickable chips (runs `open_search('tag:"x"')`) and show the 12 most used tags under "categories" on Home.

## Checked and fine
- Search latency (store): 1-12 ms words, 12-21 ms with vectors, 542 links; first query vector 277 ms, later 86 ms (off the main thread, last-typed wins).
- Special characters in search (`" * NEAR( OR - \ % _`): no SQL/FTS errors.
- Import round trips (JSON, HTML export) with umlauts, quotes, commas, newlines in notes; 20 000-link `add` in 1.7 s in one transaction.
- Concurrency: window editing notes 161 times while `bkmarker work` read and indexed 5 pages: no lock errors, final note kept, max `flush` 6 ms. `check` marked a 404 and an unknown host as gone (20 s pause by design).
- Undo for star, later, category, trash (single and multi), join, rename category; empty library: all 9 pages open without errors; `bkmarker test` passes.
- Real keys: Ctrl+number, typing in search, Escape flows; `bkmarker add/import/export/status` messages and exit codes.
- seek: `--list` 0.37 s for 1630 entries.

## Not tested
- Ask, Discover, "ask Claude" summary, "let Claude propose" (no claude credentials in the sandbox); only the prompt code read.
- GitHub stars import, real browser imports (`read_places`, no browser profile in the sandbox), `bkmarker work` over many pages, `check` over the whole library (forbidden).
- Drag and drop onto categories/files, QR share, xdg-open, notifications, fuzzel parts of seek/pick (no fuzzel UI).
- Window startup time (my timing script printed nothing).
