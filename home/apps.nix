# GUI applications.
{
  inputs,
  config,
  osConfig,
  lib,
  pkgs,
  unstable,
  ...
}:

let
  zen = inputs.zen-browser.packages.${pkgs.stdenv.hostPlatform.system}.default;
  amo = name: {
    install_url = "https://addons.mozilla.org/firefox/downloads/latest/${name}/latest.xpi";
    installation_mode = "normal_installed";
  };
  # Feature `browser`: these apply to every profile, the work one included,
  # and to Firefox (an app) too.
  # ponytail: policies only. Profiles are still created in the browser
  # (`zen-beta -P`); the flake's home-manager module can declare those too.
  policies = {
    DisableTelemetry = true;
    DisableFirefoxStudies = true;
    DisablePocket = true;
    DontCheckDefaultBrowser = true;
    # KeePassXC holds the passwords
    OfferToSaveLogins = false;
    PasswordManagerEnabled = false;
    ExtensionSettings = {
      "uBlock0@raymondhill.net" = amo "ublock-origin";
      "keepassxc-browser@keepassxc.org" = amo "keepassxc-browser";
    };
  };
  # Optional apps: on/off per host in hosts/<host>/apps.nix (`hub apps`).
  # New app: a line here and a line in every host's apps.nix.
  catalog = with pkgs; {
    # more browsers next to Zen (always there); `defaults browser` picks the default
    firefox =
      if osConfig.hub.features.browser or false then
        wrapFirefox firefox-unwrapped { extraPolicies = policies; }
      else
        firefox;
    chromium = chromium;
    thunderbird = thunderbird;
    spotify = callPackage ../pkgs/spotify.nix { };
    mullvad = mullvad-vpn; # GUI; the daemon is in modules/network.nix
    obsidian = obsidian;
    anki = anki-bin;
    zotero = zotero;
    onlyoffice = callPackage ../pkgs/onlyoffice.nix { };
    libreoffice = libreoffice;
    vscode = vscode;
    opencode = unstable.opencode; # moves fast, like claude-code
    gimp = gimp;
    inkscape = inkscape; # also `fig`
    krita = krita;
    darktable = darktable;
    audacity = audacity;
    kdenlive = kdePackages.kdenlive;
    qalculate = qalculate-gtk;
    openscreen = callPackage ../pkgs/openscreen.nix { };
    godot = godot;
    aseprite = aseprite;
    # Blender's Wayland backend misbehaves under sway; run it through XWayland.
    blender = symlinkJoin {
      name = "blender";
      paths = [ blender ];
      nativeBuildInputs = [ makeWrapper ];
      postBuild = "wrapProgram $out/bin/blender --unset WAYLAND_DISPLAY";
    };
    freecad = freecad;
    vlc = vlc;
    calibre = calibre;
    signal = signal-desktop;
    element = element-desktop;
    telegram = telegram-desktop;
    discord = vesktop; # Discord with Wayland screen sharing
  };
  wanted = osConfig.hub.apps;
  unknown = lib.attrNames (lib.removeAttrs wanted (lib.attrNames catalog));
  u = osConfig.hub.user;
in
{
  assertions = [
    {
      assertion = unknown == [ ];
      message = "hosts/<host>/apps.nix names apps that home/apps.nix does not know: ${toString unknown}";
    }
  ];

  home.packages = lib.attrValues (lib.filterAttrs (n: _: wanted.${n} or false) catalog) ++ [
    (
      if osConfig.hub.features.browser or false then
        # the flake's own wrapper; its `.override { extraPolicies }` is lost
        # when the browser is wrapped, so the policies go to the wrapper here
        import "${inputs.zen-browser}/wrap-zen.nix" pkgs.wrapFirefox zen.unwrapped {
          icon = "zen-browser";
          extraPolicies = policies;
        }
      else
        zen
    )
    pkgs.keepassxc # always: the key hub (SSH agent, secret service)
  ];

  # KeePassXC is the key hub: its database serves SSH keys to the agent and
  # passwords to applications (secret service). The app rewrites its own
  # settings file, so it is only seeded once and stays writable. Per-key and
  # per-entry setup is done in the app, see docs/INSTALL.md.
  home.activation.keepassxcSeed = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    ini="${config.xdg.configHome}/keepassxc/keepassxc.ini"
    if [ ! -e "$ini" ] || [ -L "$ini" ]; then
      run rm -f "$ini"
      run mkdir -p "$(dirname "$ini")"
      run cp ${pkgs.writeText "keepassxc.ini" ''
        [GUI]
        ShowTrayIcon=true
        MinimizeOnClose=true

        [SSHAgent]
        Enabled=true

        [FdoSecrets]
        Enabled=true
      ''} "$ini"
      run chmod 600 "$ini"
    fi
  '';

  # Which app opens what: seeded once with the system's own viewers, then
  # changed with `defaults` (settings window, Apps), which rewrites the file.
  home.activation.mimeSeed = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    f="${config.xdg.configHome}/mimeapps.list"
    if [ ! -e "$f" ]; then
      run cp ${
        let
          pick = app: mimes: map (m: "${m}=${app}.desktop") mimes;
        in
        pkgs.writeText "mimeapps.list" (
          lib.concatLines (
            [ "[Default Applications]" ]
            ++ pick "zen-beta" [
              "x-scheme-handler/http"
              "x-scheme-handler/https"
              "text/html"
              "application/xhtml+xml"
            ]
            ++ pick "org.pwmt.zathura-pdf-mupdf" [ "application/pdf" ]
            ++ pick "imv" [
              "image/png"
              "image/jpeg"
              "image/gif"
              "image/webp"
              "image/bmp"
              "image/tiff"
            ]
            ++ pick "mpv" [
              "video/mp4"
              "video/x-matroska"
              "video/webm"
              "video/quicktime"
              "video/x-msvideo"
              "audio/mpeg"
              "audio/flac"
              "audio/ogg"
              "audio/x-wav"
              "audio/mp4"
            ]
            ++ pick "org.gnome.Nautilus" [ "inode/directory" ]
          )
        )
      } "$f"
      run chmod 644 "$f"
    fi
  '';

  # Feature `mail`: aerc's settings linked live like the rest of config/; the
  # account is written from the user file (no password in it: it comes from
  # the secret, so aerc.conf allows a readable accounts.conf).
  xdg.configFile = lib.mkIf (osConfig.hub.features.mail or false) (
    let
      u = osConfig.hub.user;
      login = lib.replaceStrings [ "@" ] [ "%40" ] u.email;
    in
    {
      "aerc/aerc.conf".source =
        config.lib.file.mkOutOfStoreSymlink "${osConfig.hub.dir}/config/aerc/aerc.conf";
      "aerc/accounts.conf".text = ''
        [mail]
        source = imaps://${login}@${u.mail.imap}
        source-cred-cmd = cat /run/secrets/icloud
        outgoing = smtp://${login}@${u.mail.smtp}
        outgoing-cred-cmd = cat /run/secrets/icloud
        default = INBOX
        from = ${u.fullName} <${u.email}>
        copy-to = ${u.mail.sent}
      '';
    }
  );

  # the default browser (`defaults browser`, settings window), not a fixed one
  home.sessionVariables.BROWSER = "xdg-open";

  # App `thunderbird`: the account is set up in the app (Thunderbird keeps
  # passwords only in its own store; it is the app password from the secret
  # `icloud`). What the app gets wrong is fixed here: sent mail, drafts and trash
  # go to the server's folders (user file: mail.sent/drafts/trash), so what is
  # sent from Thunderbird shows in the phone's Sent folder too. Thunderbird's
  # keys (server2, id1) differ per profile, so they are read from each profile's
  # prefs.js and the folders written into its user.js, which Thunderbird reads
  # at every start. Not home-manager's programs.thunderbird: that one makes its
  # own profile in ~/.thunderbird, which Thunderbird then prefers to the
  # profile in ~/.config/thunderbird (calendars and contacts seemed gone).
  # Dates follow the system's LC_TIME (en_GB in modules/core.nix: day/month/year,
  # 24-hour clock) instead of the app's en-US: intl.regional_prefs.use_os_locales.
  home.activation.thunderbirdFolders = lib.mkIf (wanted.thunderbird or false) (
    lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      run ${pkgs.writeShellScript "thunderbird-folders" ''
        export PATH=${
          lib.makeBinPath [
            pkgs.coreutils
            pkgs.gnugrep
            pkgs.gnused
          ]
        }
        host=${lib.escapeShellArg (lib.head (lib.splitString ":" u.mail.imap))}
        enc() { local s=''${1//%/%25}; s=''${s// /%20}; printf %s "''${s//@/%40}"; }
        hre=''${host//./\\.}
        for prefs in "$HOME"/.config/thunderbird/*/prefs.js; do
          [ -e "$prefs" ] || continue
          out=$(dirname "$prefs")/user.js
          if [ -e "$out" ] && ! head -1 "$out" | grep -q '^// ophub'; then continue; fi # the user's own
          pref() { sed -nE "s/^user_pref\(\"$1\", \"?([^\"]*)\"?\);$/\1/p" "$prefs"; }
          lines='user_pref("intl.regional_prefs.use_os_locales", true);'$'\n'
          for s in $(sed -nE "s/^user_pref\(\"mail\.server\.([A-Za-z0-9_]+)\.hostname\", \"$hre\"\);$/\1/p" "$prefs"); do
            base="imap://$(enc "$(pref "mail\.server\.$s\.userName")")@$host"
            lines+="user_pref(\"mail.server.$s.trash_folder_name\", \"${u.mail.trash}\");"$'\n'
            for a in $(sed -nE "s/^user_pref\(\"mail\.account\.([A-Za-z0-9_]+)\.server\", \"$s\"\);$/\1/p" "$prefs"); do
              for i in $(pref "mail\.account\.$a\.identities" | tr , ' '); do
                lines+="user_pref(\"mail.identity.$i.fcc\", true);"$'\n'
                lines+="user_pref(\"mail.identity.$i.fcc_folder\", \"$base/$(enc ${lib.escapeShellArg u.mail.sent})\");"$'\n'
                lines+="user_pref(\"mail.identity.$i.fcc_folder_picker_mode\", \"1\");"$'\n'
                lines+="user_pref(\"mail.identity.$i.draft_folder\", \"$base/$(enc ${lib.escapeShellArg u.mail.drafts})\");"$'\n'
                lines+="user_pref(\"mail.identity.$i.drafts_folder_picker_mode\", \"1\");"$'\n'
              done
            done
          done
          printf '// ophub (home/apps.nix): dates in the system format; the server folders for sent mail, drafts, trash\n%s' "$lines" >"$out"
        done
      ''}
    ''
  );
}
