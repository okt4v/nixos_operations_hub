# Tab completion for the hub's own commands (every script in bin/, and `hub <recipe> ...`):
# what each command's header (or `<cmd> help`) says it takes, with live names (features,
# switches, palettes, widgets, subjects...). The work is config/zsh/complete.py; sourced
# after carapace (home/shell.nix), so these win over its completions for the same names.
_hub_complete_py=${0:A:h}/complete.py

_hub_complete() {
  local -a lines vals open hint
  local l
  lines=("${(@f)$(HUB_CUR=${(Q)PREFIX} python3 -I $_hub_complete_py ${words[1]:t} "${(@Q)words[2,CURRENT-1]}" 2>/dev/null)}")
  for l in $lines; do
    case $l in
      '') ;;
      @files) _files; return ;;
      @files:*) _files -W ${l#@files:}; return ;;
      @msg:*) hint+=${l#@msg:} ;;
      */|*/:*) open+=$l ;; # subject/ : the topic follows without a space
      *) vals+=$l ;;
    esac
  done
  (( $#vals )) && _describe -V -t hub-values 'value' vals
  (( $#open )) && _describe -V -t hub-open 'value' open -S ''
  (( $#vals + $#open )) || { (( $#hint )) && _message -r "‹${(j:, :)hint}›"; }
  return 0 # nothing to offer means nothing, not a list of files
}

compdef _hub_complete ${0:A:h:h:h}/bin/*(N*:t)
