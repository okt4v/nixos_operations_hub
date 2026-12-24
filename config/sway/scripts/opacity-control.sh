#!/usr/bin/env bash
# opacity-control.sh increase|decrease: in kitty its background, elsewhere every window, by 5 %.
# It starts from what is set (`look term` for kitty) and lasts until the next `theme` or `look`.
set -u
run=${XDG_RUNTIME_DIR:-/tmp}
step=5
[ "${1:-}" = increase ] || step=-5
next() { # next <file> <start>: the new percent, kept in the file
  local v
  v=$(cat "$1" 2>/dev/null) || v=
  v=$((${v:-$2} + step))
  [ "$v" -le 100 ] || v=100
  [ "$v" -ge 10 ] || v=10
  echo "$v" | tee "$1"
}
frac() { printf '%d.%02d' $(($1 / 100)) $(($1 % 100)); }

read -r app pid < <(swaymsg -t get_tree | jq -r '.. | objects | select(.focused == true and .pid) | "\(.app_id) \(.pid)"')
sock=$run/kitty-${pid:-0} # listen_on, home/desktop.nix
if [ "${app:-}" = kitty ] && [ -S "$sock" ]; then
  timeout 2 kitty @ --to "unix:$sock" set-background-opacity "$(frac "$(next "$run/hub-opacity-$pid" "$(look get term)")")"
else
  swaymsg "[title=.*] opacity $(frac "$(next "$run/hub-opacity" 100)")" >/dev/null
fi
