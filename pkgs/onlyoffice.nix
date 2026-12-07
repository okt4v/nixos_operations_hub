# ONLYOFFICE whose GTK dialogs (save before closing?) have text, not boxes.
# It runs in a sandbox with a /usr/share/fonts of its own, and the machine has
# another one (modules/play.nix). fontconfig keeps its list of a directory by
# path and date, and everything from the nix store is from 1970: it took the
# machine's list and looked for fonts that are not there. So the sandbox gets
# empty font caches; the system's fonts have theirs in the store.
{ onlyoffice-desktopeditors, buildFHSEnv }:

onlyoffice-desktopeditors.override {
  buildFHSEnv =
    args:
    buildFHSEnv (
      args
      // {
        extraBwrapArgs = (args.extraBwrapArgs or [ ]) ++ [
          # only where it exists: the sandbox may not make it in /var
          "$([ -d /var/cache/fontconfig ] && echo --tmpfs /var/cache/fontconfig)"
          ''--tmpfs "''${XDG_CACHE_HOME:-$HOME/.cache}/fontconfig"''
        ];
      }
    );
}
