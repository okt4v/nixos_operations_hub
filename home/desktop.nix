# Desktop session for the user. Everything under config/ is linked live into
# ~/.config: edit the file in the repo, reload the app, no rebuild.
{
  config,
  osConfig,
  pkgs,
  lib,
  ...
}:

let
  live = path: config.lib.file.mkOutOfStoreSymlink "${osConfig.hub.dir}/${path}";
  pal = "${config.xdg.configHome}/pal/current";
  nspire = osConfig.hub.features.nspire or false;
  # the settings and widgets apps (config/apps): GTK 4 from Python; their source stays live in the repo
  hubApp =
    name: file:
    pkgs.writeShellScriptBin name ''
      export GI_TYPELIB_PATH=${
        lib.makeSearchPath "lib/girepository-1.0" (
          with pkgs;
          [
            gtk4
            pango.out
            gdk-pixbuf
            harfbuzz
            graphene
            glib.out
            gobject-introspection
          ]
        )
      }
      # GTK's own settings: without them its file dialog ends the app
      export XDG_DATA_DIRS=${pkgs.gtk4}/share/gsettings-schemas/${pkgs.gtk4.name}:$XDG_DATA_DIRS
      exec ${
        pkgs.python3.withPackages (p: [ p.pygobject3 ])
      }/bin/python3 ${osConfig.hub.dir}/config/apps/${file} "$@"
    '';
  # `computer` (feature computeruse): its keyboard and the pointer's glow (config/computer)
  computerHelper = pkgs.writeShellScriptBin "computer-helper" ''
    export GI_TYPELIB_PATH=${
      lib.makeSearchPath "lib/girepository-1.0" (
        with pkgs;
        [
          gtk4
          gtk4-layer-shell
          at-spi2-core
          pango.out
          gdk-pixbuf
          harfbuzz
          graphene
          glib.out
          gobject-introspection
        ]
      )
    }
    tool=$1
    shift
    # the layer shell has to be loaded before GTK's Wayland library
    [ "$tool" != glow ] || export LD_PRELOAD=${pkgs.gtk4-layer-shell}/lib/libgtk4-layer-shell.so
    exec ${
      pkgs.python3.withPackages (p: [
        p.pygobject3
        p.pycairo
      ])
    }/bin/python3 ${osConfig.hub.dir}/config/computer/$tool.py "$@"
  '';
in
{
  # the launcher (fuzzel, Super+Space): every hub app as "hub <Name>", with its icon
  # hub-<icon> (logo/apps, installed by modules/branding.nix). Each GTK app's entry is
  # named by its app_id, so whatever shows a window's icon finds it.
  xdg.desktopEntries = lib.mapAttrs (
    _: e:
    e
    // {
      name = "hub ${e.name}";
      icon = "hub-${e.icon}";
      terminal = false;
    }
  ) ({
    "hub.settings" = {
      name = "Settings";
      genericName = "Look, apps, system, desktop, help";
      comment = "Palette, wallpaper, fonts, default apps, features, updates, the bar (settings, Super+Shift+W)";
      exec = "settings-app";
      icon = "settings";
      categories = [ "Settings" ];
    };
    "hub.themes" = {
      name = "Themes";
      genericName = "Palette, wallpaper, fonts and effects as one choice";
      comment = "Pick a theme, make the terminal see-through, save what you see as a theme (theme app, Super+Shift+T)";
      exec = "themes-app";
      icon = "themes";
      categories = [ "Settings" ];
    };
    "hub.widgets" = {
      name = "Widgets";
      genericName = "The wallpaper dashboard: what shows where";
      comment = "Switch widgets on and off, move them, pick their fields (widgets app, Super+Ctrl+W)";
      exec = "widgets-app";
      icon = "widgets";
      categories = [ "Settings" ];
    };
    "hub.learn" = {
      name = "Learn";
      genericName = "Study: cards, today's plan, AI tutor";
      comment = "Spaced-repetition cards, today's plan, blurt and practice sheets with Claude, stats (learn app, Super+Ctrl+L)";
      exec = "learn-app";
      icon = "learn";
      categories = [ "Education" ];
    };
    "hub.bkmarker" = {
      name = "bkmarker";
      genericName = "Bookmarks: every page you saved, searchable";
      comment = "Save links, find them by what they say, ask Claude about them (bkmarker app, Super+Ctrl+B)";
      exec = "bkmarker-app";
      icon = "bkmarker";
      categories = [ "Network" ];
    };
    "hub.day" = {
      name = "Day";
      genericName = "Today: what to get done, sessions, reminders, the evening";
      comment = "The morning page, the week's study plan, habits, the evening close (day, Super+Ctrl+T)";
      exec = "day-app";
      icon = "day";
      categories = [ "Utility" ];
    };
    "hub.screentime" = {
      name = "Screen Time";
      genericName = "Where the hours went: apps, programs, websites";
      comment = "The Time page of the day window (day app time)";
      exec = "day-app time";
      icon = "screentime";
      categories = [ "Utility" ];
    };
    "hub.mdview" = {
      name = "Markdown";
      genericName = "Markdown viewer with zathura's keys";
      comment = "Shows a Markdown file and draws it again on every save (mdview <file>)";
      exec = "mdview %f";
      icon = "mdview";
      mimeType = [ "text/markdown" ];
      noDisplay = true; # it needs a file: from the file manager, nvim or a terminal
      categories = [ "Viewer" ];
    };
    "hub.docs" = {
      name = "Docs";
      genericName = "The guide, every key and command";
      comment = "Everything about this system as one page, with search (docs, Super+F1)";
      exec = "docs";
      icon = "docs";
      categories = [ "Documentation" ];
    };
  }
  // lib.optionalAttrs nspire {
    "hub.nspire" = {
      name = "Nspire";
      genericName = "TI-Nspire calculator: files, screenshots, scripts";
      comment = "Move files to and from the calculator, back it up, take its screenshot, send Python (nspire app)";
      exec = "nspire-app";
      icon = "nspire";
      categories = [ "Education" ];
    };
  });

  xdg.configFile = {
    "sway".source = live "config/sway";
    "waybar".source = live "config/waybar";
    "kanshi".source = live "config/kanshi";
    "eww".source = live "config/eww";
    "btop/btop.conf".source = live "config/btop/btop.conf";
    "lsd".source = live "config/lsd";
    "fastfetch/logo.txt".source = live "config/fastfetch/logo.txt";
    "fastfetch/config.jsonc".source = config.lib.file.mkOutOfStoreSymlink "${pal}/fastfetch.jsonc";
    "mako/config".source = config.lib.file.mkOutOfStoreSymlink "${pal}/mako";
    "wl-kbptr/config".source = config.lib.file.mkOutOfStoreSymlink "${pal}/wl-kbptr";

    "swappy/config".text = ''
      [Default]
      save_dir=$HOME/med/img/shot
      save_filename_format=%Y%m%d-%H%M%S.png
    '';

    # selected text goes to the clipboard (Ctrl+V), not only the primary selection
    "zathura/zathurarc".text = ''
      set selection-clipboard clipboard
      # colours and font from the palette (theme); Ctrl+R recolors the pages too
      include ${pal}/zathura
      set adjust-open width
      set scroll-page-aware true
      set statusbar-home-tilde true
      set window-title-basename true
    '';

    "fuzzel/fuzzel.ini".text = ''
      include=${pal}/fuzzel.ini

      [main]
      terminal=kitty
      lines=12
      width=42
      prompt=>
      horizontal-pad=16
      vertical-pad=10
      inner-pad=4
      image-size-ratio=0.5
      match-mode=fzf
    ''; # border and corners: the palette file (look corners)
  };

  # Scripts are live too: `hub.dir/bin` is on PATH.
  home.sessionPath = [ "${osConfig.hub.dir}/bin" ];

  programs.kitty = {
    enable = true;
    shellIntegration.enableZshIntegration = true;
    settings = {
      enable_audio_bell = false;
      visual_bell_duration = "0.0";
      allow_remote_control = true;
      # `theme` and `look term` set the opacity of open windows through it (a config reload does not);
      # in the runtime dir, which only the user can open
      listen_on = "unix:\${XDG_RUNTIME_DIR}/kitty-{kitty_pid}";
      font_size = "12.0";
    };
    keybindings = {
      "ctrl+minus" = "change_font_size current -2.0";
      "ctrl+equal" = "change_font_size current +2.0";
      "ctrl+plus" = "change_font_size current +2.0";
      "ctrl+0" = "change_font_size current 0";
      "shift+enter" = "send_text all \\x1b[13;2u";
      # kitty sends Ctrl+Backspace as ^H, the same byte as Ctrl+H, so tmux took it for its
      # Ctrl+h (pane left); this is the CSI-u form tmux, Claude Code, nvim and zsh (init.zsh) know
      "ctrl+backspace" = "send_text all \\x1b[127;5u";
    };
    extraConfig = "include ${pal}/kitty.conf";
  };

  # `theme` switches these two at runtime through gsettings.
  gtk = {
    enable = true;
    theme = {
      name = "adw-gtk3-dark";
      package = pkgs.adw-gtk3;
    };
    iconTheme = {
      name = "Papirus-Dark";
      package = pkgs.papirus-icon-theme;
    };
  };

  # Qt apps through qt5ct/qt6ct, whose settings `theme` writes (palette
  # colours with `look toolkit on`, else Fusion's own)
  qt = {
    enable = true;
    platformTheme.name = "qtct";
  };

  # The timers' PATH starts with hub's bin/: util-linux has a `look` of its own.
  # `look daily`: a new wallpaper each day (only if switched on; also at login)
  systemd.user.services.hub-wall = {
    Unit.Description = "Daily wallpaper (look daily)";
    Service = {
      Type = "oneshot";
      Environment = "PATH=${osConfig.hub.dir}/bin:/run/wrappers/bin:/etc/profiles/per-user/${config.home.username}/bin:/run/current-system/sw/bin";
      ExecStart = "${osConfig.hub.dir}/bin/look daily";
    };
  };
  systemd.user.timers.hub-wall = {
    Unit.Description = "Daily wallpaper (look daily)";
    Timer = {
      OnCalendar = "daily";
      Persistent = true;
    };
    Install.WantedBy = [ "timers.target" ];
  };

  # `upd fetch` (look updates): is the repo ahead of this machine? Only looks;
  # updating is the bar's "update" button. `notifs quiet` (look quiet): do not
  # disturb from 22:00 to 07:00.
  systemd.user.services.hub-upd = {
    Unit.Description = "Look for new commits in the repo (upd)";
    Service = {
      Type = "oneshot";
      Environment = "PATH=${osConfig.hub.dir}/bin:/run/wrappers/bin:/etc/profiles/per-user/${config.home.username}/bin:/run/current-system/sw/bin";
      ExecStart = "${osConfig.hub.dir}/bin/upd fetch";
    };
  };
  systemd.user.timers.hub-upd = {
    Unit.Description = "Hourly repo check (upd)";
    Timer = {
      OnStartupSec = "2min";
      OnUnitActiveSec = "1h";
    };
    Install.WantedBy = [ "timers.target" ];
  };
  # `notifs digest tick`: one summary of the held apps at the digest's times (nothing unless an app is held)
  systemd.user.services.hub-digest = {
    Unit.Description = "Summary of held notifications (notifs digest)";
    Service = {
      Type = "oneshot";
      Environment = "PATH=${osConfig.hub.dir}/bin:/run/wrappers/bin:/etc/profiles/per-user/${config.home.username}/bin:/run/current-system/sw/bin";
      ExecStart = "${osConfig.hub.dir}/bin/notifs digest tick";
    };
  };
  systemd.user.timers.hub-digest = {
    Unit.Description = "Summary of held notifications (notifs digest)";
    Timer.OnCalendar = "*:0/15";
    Install.WantedBy = [ "timers.target" ];
  };
  systemd.user.services.hub-quiet = {
    Unit.Description = "Do not disturb at night (look quiet)";
    Service = {
      Type = "oneshot";
      Environment = "PATH=${osConfig.hub.dir}/bin:/run/wrappers/bin:/etc/profiles/per-user/${config.home.username}/bin:/run/current-system/sw/bin";
      ExecStart = "${osConfig.hub.dir}/bin/notifs quiet";
    };
  };
  systemd.user.timers.hub-quiet = {
    Unit.Description = "Do not disturb at night (look quiet)";
    Timer.OnCalendar = [
      "*-*-* 22:00:00"
      "*-*-* 07:00:00"
    ];
    Install.WantedBy = [ "timers.target" ];
  };

  # `learn nudge` (look nudges): today's plan in the morning; the streak in the evening if
  # nothing was studied yet (with the lessons not put in yet, and the weekly report on Sundays)
  systemd.user.services.hub-learn-nudge = {
    Unit.Description = "Study reminders (learn nudge)";
    Service = {
      Type = "oneshot";
      Environment = "PATH=${osConfig.hub.dir}/bin:/run/wrappers/bin:/etc/profiles/per-user/${config.home.username}/bin:/run/current-system/sw/bin";
      ExecStart = "${pkgs.writeShellScript "learn-nudge" ''
        if [ "$(date +%H)" -lt 12 ]; then exec learn nudge morning; else exec learn nudge evening; fi
      ''}";
    };
  };
  systemd.user.timers.hub-learn-nudge = {
    Unit.Description = "Study reminders (learn nudge)";
    Timer.OnCalendar = [
      "*-*-* 08:00:00"
      "*-*-* 19:30:00"
    ];
    Install.WantedBy = [ "timers.target" ];
  };

  # `learn untis sync`, `learn edu sync`: timetable changes, homework and tests from WebUntis, assignments and material
  # from eduvidual, with a notification for new ones (look nudges). Each does nothing until you signed in (the learn window)
  systemd.user.services.hub-learn-untis = {
    Unit.Description = "WebUntis and eduvidual (learn untis sync, learn edu sync)";
    Service = {
      Type = "oneshot";
      Environment = "PATH=${osConfig.hub.dir}/bin:/run/wrappers/bin:/etc/profiles/per-user/${config.home.username}/bin:/run/current-system/sw/bin";
      ExecStart = [
        # "-": offline, or one of them is down: the window says so, and the other one still runs
        "-${osConfig.hub.dir}/bin/learn untis sync --quiet --notify --older=20"
        "-${osConfig.hub.dir}/bin/learn edu sync --quiet --notify --older=20"
      ];
    };
  };
  systemd.user.timers.hub-learn-untis = {
    Unit.Description = "WebUntis and eduvidual (learn untis sync, learn edu sync)";
    Timer = {
      OnCalendar = "*-*-* 06..22:00/30:00";
      RandomizedDelaySec = "5min";
      Persistent = true;
    };
    Install.WantedBy = [ "timers.target" ];
  };

  # Weekly: build the updated system in the background and report what would
  # change. Applying stays manual (`hub update`).
  systemd.user.services.hub-update = {
    Unit.Description = "Check for system updates";
    Service = {
      Type = "oneshot";
      Environment = "PATH=/run/wrappers/bin:/etc/profiles/per-user/${config.home.username}/bin:/run/current-system/sw/bin";
      ExecStart = "${osConfig.hub.dir}/bin/upd-check";
    };
  };
  systemd.user.timers.hub-update = {
    Unit.Description = "Weekly system update check";
    Timer = {
      OnCalendar = "weekly";
      Persistent = true;
      RandomizedDelaySec = "2h";
    };
    Install.WantedBy = [ "timers.target" ];
  };

  home.pointerCursor = {
    gtk.enable = true;
    package = pkgs.bibata-cursors;
    name = "Bibata-Modern-Classic";
    size = 18;
  };

  home.packages = with pkgs; [
    computerHelper
    (hubApp "settings-app" "settings.py") # the settings window (settings, Super+Shift+W)
    (hubApp "themes-app" "themes.py") # themes: palette, wallpaper, fonts, effects (theme app, Super+Shift+T)
    (hubApp "widgets-app" "widgets.py") # the widgets app (widgets app, Super+Ctrl+W)
    (hubApp "learn-app" "learnapp.py") # the study window (learn app, Super+Ctrl+L)
    (hubApp "bkmarker-app" "bkmarkerapp.py") # the link library (bkmarker app, Super+Ctrl+B)
    (hubApp "day-app" "dayapp.py") # the morning, the evening, the hours (day, Super+Ctrl+T)
    (hubApp "mdview-app" "mdview.py") # the Markdown viewer (mdview <file>, \ll in nvim)
    llama-cpp # `bkmarker`: search by meaning, here on the machine
    yt-dlp # `bkmarker`: a saved video's length and transcript
    poppler-utils # `bkmarker`: the text of a saved PDF
    (writeShellScriptBin "learn-python" ''exec ${python3}/bin/python3 "$@"'') # `learn` (config/learn): standard library only
    piper-tts # `learn say`: natural voices for language cards (`learn voices` fetches them)
    espeak-ng # `learn say` without a piper voice (and Latin)
    glib # gsettings, used by `theme`
    libqalculate # qalc, used by `menu calc`
    bemoji # `menu emoji`
    kanshi
    eww # wallpaper dashboard, `widgets`
    playerctl # music widget, media in the bar and panel
    nvd # package diff for `upd-check`
    nwg-displays # `hub mon`
    wl-mirror # `mode present`
    tesseract # `grab text`
    zbar # `grab qr`
  ]
  ++ lib.optional nspire (hubApp "nspire-app" "nspireapp.py"); # the calculator (nspire app)
}
