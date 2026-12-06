# school — notes, references, and the study window (learn: today's plan, cards).
up() {
  pp balanced
  running obsidian || on 1 obsidian
  running zen || on 2 zen-beta
  running zotero || on 3 zotero
  pgrep -f learnapp.py >/dev/null || swaymsg exec "learn app" >/dev/null
}
