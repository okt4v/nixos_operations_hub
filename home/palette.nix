# One palette, every app. The colours are plain files in config/palette/;
# `theme` (bin/theme) turns them into per-app colour files under
# ~/.config/pal/<name>/ and flips ~/.config/pal/current. No rebuild.
# This only makes sure the files exist before the first login.
{ osConfig, lib, ... }:

{
  home.activation.palette = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    hubPal() { # at every boot this holds up the login (0.7 s): only when something it reads has changed
      local hub=${osConfig.hub.dir} pal="$HOME/.config/pal"
      [ -x "$hub/bin/theme" ] || return 0
      if [ -e "$pal/.generated" ] && [ -e "$pal/current" ] && [ -z "$(find "$hub/bin" "$hub/config" "$hub/logo" \
        "$pal/font" "$pal/look" "$pal/palettes" -name __pycache__ -prune -o -newer "$pal/.generated" -print -quit 2>/dev/null)" ]; then return 0; fi
      run "$hub/bin/theme" gen && run touch "$pal/.generated"
    }
    hubPal
  '';
}
