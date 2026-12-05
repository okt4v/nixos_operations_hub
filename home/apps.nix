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
    spotify = spotify;
    mullvad = mullvad-vpn; # GUI; the daemon is in modules/network.nix
    obsidian = obsidian;
    anki = anki-bin;
    zotero = zotero;
    onlyoffice = onlyoffice-desktopeditors;
    libreoffice = libreoffice;
    vscode = unstable.vscode; # ponytail: fails to build on 26.05 (patchPhase); back to stable once fixed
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
  # Thunderbird with the account from the user file (below), installed by
  # programs.thunderbird then, not as a plain package
  u = osConfig.hub.user;
  tbAccount =
    (wanted.thunderbird or false) && u.email != "" && u.mail.imap != "" && u.mail.smtp != "";
  unknown = lib.attrNames (lib.removeAttrs wanted (lib.attrNames catalog));
in
{
  assertions = [
    {
      assertion = unknown == [ ];
      message = "hosts/<host>/apps.nix names apps that home/apps.nix does not know: ${toString unknown}";
    }
  ];

  home.packages =
    lib.attrValues (
      lib.filterAttrs (n: _: (wanted.${n} or false) && !(n == "thunderbird" && tbAccount)) catalog
    )
    ++ [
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

  # App `thunderbird`: the mail account from the user file. Thunderbird keeps
  # passwords only in its own store, so it asks once for the app password (the
  # one in the secret `icloud`). Sent mail, drafts and trash are the server's
  # folders (user file: mail.sent/drafts/trash), not Thunderbird's local ones,
  # so what is sent here shows in the phone's Sent folder too.
  programs.thunderbird = lib.mkIf tbAccount {
    enable = true;
    profiles.default.isDefault = true;
  };
  accounts.email.accounts = lib.mkIf tbAccount {
    mail =
      let
        hostPort = hp: lib.splitString ":" hp;
        imap = hostPort u.mail.imap;
        smtp = hostPort u.mail.smtp;
        imapPort = lib.toInt (lib.elemAt imap 1);
        smtpPort = lib.toInt (lib.elemAt smtp 1);
        # Thunderbird's folder URI: imap://user%40domain@host/Folder%20Name
        folder =
          name:
          "imap://${lib.replaceStrings [ "@" ] [ "%40" ] u.email}@${lib.head imap}/${
            lib.replaceStrings [ " " ] [ "%20" ] name
          }";
      in
      {
        primary = true;
        address = u.email;
        realName = u.fullName;
        userName = u.email;
        imap = {
          host = lib.head imap;
          port = imapPort;
          tls = {
            enable = true;
            useStartTls = imapPort != 993;
          };
        };
        smtp = {
          host = lib.head smtp;
          port = smtpPort;
          tls = {
            enable = true;
            useStartTls = smtpPort != 465;
          };
        };
        thunderbird = {
          enable = true;
          settings = id: { "mail.server.server_${id}.trash_folder_name" = u.mail.trash; };
          perIdentitySettings = id: {
            "mail.identity.id_${id}.fcc" = true;
            "mail.identity.id_${id}.fcc_folder" = folder u.mail.sent;
            "mail.identity.id_${id}.fcc_folder_picker_mode" = "1";
            "mail.identity.id_${id}.draft_folder" = folder u.mail.drafts;
            "mail.identity.id_${id}.drafts_folder_picker_mode" = "1";
          };
        };
      };
  };
}
