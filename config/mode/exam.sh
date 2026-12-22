# exam — a timed practice test: notifications held, no sleeping, the minutes left in the bar, a note at 5 minutes and at the end (mode exam 90; 50 without)
up() {
  min=${MODE_ARG:-50}
  case $min in '' | *[!0-9]*) min=50 ;; esac
  rt=${XDG_RUNTIME_DIR:-/tmp}
  echo $(($(date +%s) + min * 60)) >"$rt/mode-end"
  dnd on
  systemd-inhibit --what=idle --who=mode --why=exam sleep $((min * 60 + 60)) &
  echo $! >"$rt/mode-exam.pid"
  # the bar's minutes, the 5-minute note and the end: one unit, ended by down()
  # shellcheck disable=SC2016,SC2154 # the inner script's own variables; dir is bin/mode's, which sources this file
  systemd-run --user --quiet --collect --unit=hub-exam -E MIN="$min" -E RT="$rt" -E MODE="$(dirname "$(dirname "$dir")")/bin/mode" bash -c '
    end=$(cat "$RT/mode-end"); warned=
    while [ "$(date +%s)" -lt "$end" ]; do
      left=$((end - $(date +%s)))
      if [ -z "$warned" ] && [ "$left" -le 300 ] && [ "$MIN" -gt 10 ]; then
        notify-send -u critical -t 8000 -a exam "5 minutes left" "check your answers"; warned=1
      fi
      pkill -RTMIN+8 waybar; sleep $((left > 60 ? 60 : left))
    done
    notify-send -u critical -t 0 -a exam "Time is up" "$MIN minutes: pens down"
    systemd-run --user --quiet --collect "$MODE" -' >/dev/null 2>&1 || true # its own unit: down() stops this one
  pkill -RTMIN+8 waybar || true
  notify-send -u critical -t 4000 -a exam "Exam: $min minutes" "notifications held until the end; mode - stops early" || true
}
down() {
  rt=${XDG_RUNTIME_DIR:-/tmp}
  rm -f "$rt/mode-end"
  dnd off
  kill "$(cat "$rt/mode-exam.pid" 2>/dev/null)" 2>/dev/null || true
  systemctl --user stop hub-exam 2>/dev/null || true
}
