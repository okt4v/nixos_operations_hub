# Graphical session: swayfx, login, audio, bluetooth, fonts, sharing; the
# feature `splash`: a graphical boot and the login in the palette's colours.
{
  config,
  inputs,
  lib,
  pkgs,
  ...
}:

let
  # swayfx 0.6 (window animations, `look anim`): 26.11 has 0.6.1. nixos-unstable's recipes, built with
  # this system's own libraries. 0.6.2: its fix for a workspace left see-through on a new screen.
  # ponytail: drop all of this (but the slide patches) once the nixpkgs input itself has swayfx >= 0.6.2
  unstable = "${inputs.nixpkgs-unstable}/pkgs/by-name";
  swayfx-unwrapped = pkgs.callPackage "${unstable}/sw/swayfx-unwrapped/package.nix" {
    scenefx = (pkgs.callPackage "${unstable}/sc/scenefx/package.nix" { }).overrideAttrs (o: {
      patches = (o.patches or [ ]) ++ [ ../pkgs/scenefx-tree-clip.patch ];
    });
  };
  shareTechMono = pkgs.runCommand "share-tech-mono" { } ''
    mkdir -p $out/share/fonts/truetype
    cp ${
      pkgs.fetchurl {
        url = "https://github.com/google/fonts/raw/main/ofl/sharetechmono/ShareTechMono-Regular.ttf";
        sha256 = "0xr6ffvbx8516rxb5h2767fzfgp079bkgxf0b7r9m0hlfkwb3slw";
      }
    } $out/share/fonts/truetype/ShareTechMono-Regular.ttf
  '';
  # sway through the wrapper below, so that it gets CAP_SYS_NICE
  # a script, not a command with quotes: greetd's config parser stops at the """ that nixpkgs
  # writes around a string with a " in it, and then there is no login at all
  session = pkgs.writeShellScript "sway-session" "exec ${pkgs.zsh}/bin/zsh -lc 'exec ${config.security.wrapperDir}/sway-priority'";
  splash = config.hub.features.splash or false;
  # the default palette (config/palette/dark) as key = value; the console and
  # tuigreet run before anyone logs in, so they cannot follow `theme`
  pal = lib.listToAttrs (
    map
      (
        l:
        let
          m = builtins.match ''([a-z]+)="?([^"]*)"?'' l;
        in
        lib.nameValuePair (lib.elemAt m 0) (lib.elemAt m 1)
      )
      (
        lib.filter (l: builtins.match "[a-z]+=.*" l != null) (
          lib.splitString "\n" (builtins.readFile ../config/palette/dark)
        )
      )
  );
in
{
  fonts.packages = with pkgs; [
    shareTechMono
    inter
    noto-fonts
    noto-fonts-cjk-sans
    noto-fonts-color-emoji
    unscii
    nerd-fonts.departure-mono
    nerd-fonts.symbols-only # the icons of the side panel and the osd (crisp, at any size)
    # choices for `font` (settings window, Look): two more for text, three for code
    ibm-plex
    liberation_ttf # metric-compatible Arial/Times/Courier for office documents
    jetbrains-mono
    fira-code
    (google-fonts.override { fonts = [ "KleeOne" ]; }) # digi4school's handwriting font: text you write on book pages (learn's Books page)
  ];
  fonts.fontDir.enable = true;

  programs.sway = {
    enable = true;
    wrapperFeatures.gtk = true;
    # sway clears its ambient capabilities before it starts anything (see
    # sway-priority below): what it runs must not inherit CAP_SYS_NICE, and
    # bubblewrap (Steam, Flatpak, `agent`) refuses to run with it
    package = pkgs.swayfx.override {
      swayfx-unwrapped = swayfx-unwrapped.overrideAttrs (old: {
        version = "0.6.2";
        src = pkgs.fetchFromGitHub {
          owner = "wlrfx";
          repo = "swayfx";
          tag = "0.6.2";
          hash = "sha256-1CPtEK5DF1xYiJaovzLEQnhKkh5LZwhC9UEdYqtLOe0=";
        };
        # a workspace switch slides the old one off and the new one on (upstream only fades); the
        # clip in scenefx keeps a sliding workspace on its own screen. Animations advance with each drawn
        # frame by the time that passed, not on a timer out of step with the screens (judder)
        # 0.6.2 already has the libinput patch that unstable's recipe adds to 0.6.1
        patches =
          lib.filter (p: (p.name or "") != "handle-libinput-config-scroll-circular.patch") old.patches
          ++ [ ../pkgs/swayfx-workspace-slide.patch ];
        postPatch = (old.postPatch or "") + ''
          substituteInPlace sway/realtime.c \
            --replace-fail '#include <sched.h>' '#include <sched.h>
          #include <sys/prctl.h>' \
            --replace-fail 'void set_rr_scheduling(void) {' 'void set_rr_scheduling(void) {
          	prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL, 0, 0, 0);'
        '';
      });
    };
    extraPackages = with pkgs; [
      brightnessctl
      grim
      slurp
      swappy
      wf-recorder
      pulseaudio # pactl for the volume keys
      swayidle
      # `lock`: blur, clock (look lock); plain swaylock options work too. Patched: it captured every
      # screen even when nothing asks for a screenshot, and crashed when a screen went away meanwhile
      # (the screens sleep before suspend): the red screen after waking
      (swaylock-effects.overrideAttrs (o: {
        patches = (o.patches or [ ]) ++ [ ../pkgs/swaylock-effects-no-capture.patch ];
      }))
      waybar
      mako
      libnotify
      fuzzel
      cliphist
      wl-clipboard
      hyprpicker
      jq
    ];
  };
  # The compositor before the apps. With CAP_SYS_NICE sway runs its main loop
  # realtime and gets a high-priority GPU context: when a page or game keeps
  # the GPU at 100 % (a chess site at 4K did), sway's frames and the cursor no
  # longer queue behind the app's and stutter. Own name, not `sway`: test-apps
  # and sandbox start sway inside bubblewrap, where file capabilities fail.
  security.wrappers.sway-priority = {
    owner = "root";
    group = "root";
    source = "${config.programs.sway.package}/bin/sway";
    capabilities = "cap_sys_nice+ep";
  };
  security.pam.services.swaylock = { };
  # Polkit prompt agent, started by sway so it inherits the session.
  environment.etc."sway/config.d/polkit.conf".text =
    "exec ${pkgs.polkit_gnome}/libexec/polkit-gnome-authentication-agent-1";
  programs.dconf.enable = true;
  programs.ssh.startAgent = true; # KeePassXC adds and removes the keys

  # The disk passphrase already authenticated whoever booted the machine, so
  # the first session logs in directly. Logging out lands on tuigreet.
  # sway starts through the user's shell so it inherits the session variables
  # (PATH with the hub's bin/, TMUX_TMPDIR, ...) that keybindings rely on.
  services.greetd = {
    enable = true;
    settings = {
      initial_session = {
        command = "${session}";
        user = config.hub.user.name;
      };
      default_session.command = lib.concatStringsSep " " (
        [ "${pkgs.tuigreet}/bin/tuigreet --time --greeting 'ophub NixOS'" ]
        ++ lib.optional splash "--remember --asterisks --theme 'border=lightyellow;title=lightyellow;prompt=lightyellow;time=lightyellow;button=lightyellow;action=gray;text=white;input=white;container=black'"
        ++ [ "--cmd ${session}" ]
      );
    };
  };

  # splash: the boot shows the firmware logo and a spinner (and asks for the
  # disk passphrase there) instead of kernel messages; the text console uses
  # the palette's 16 colours, with its accent as bright yellow (tuigreet's frame)
  boot.plymouth.enable = splash;
  boot.consoleLogLevel = lib.mkIf splash 3;
  boot.kernelParams = lib.optionals splash [
    "quiet"
    "splash"
    "udev.log_level=3"
    "rd.udev.log_level=3"
    "systemd.show_status=auto"
  ];
  console.colors = lib.mkIf splash (
    lib.imap0 (i: c: if i == 11 then pal.acc else c) (lib.splitString " " pal.ansi)
  );

  services.power-profiles-daemon.enable = true;

  services.libinput.enable = true;

  services.printing.enable = true;
  services.gvfs.enable = true; # Nautilus: trash, phones (MTP), network shares

  # AirPlay receiver (`uxplay`) needs avahi to publish its services and these
  # fixed ports. Phone and laptop must be on the same LAN.
  services.avahi = {
    enable = true;
    openFirewall = true;
    publish = {
      enable = true;
      userServices = true;
    };
  };
  programs.localsend.enable = true;
  networking.firewall = {
    allowedTCPPorts = [
      7000
      7001
      7100
    ];
    allowedUDPPorts = [
      6000
      6001
      6002
      7011
    ];
  };

  security.rtkit.enable = true; # realtime scheduling for audio
  services.upower.enable = true; # battery state for apps

  services.pipewire = {
    enable = true;
    pulse.enable = true;
    # The X11 bell module segfaults PipeWire when Xwayland goes away.
    extraConfig.pipewire."99-no-x11-bell"."context.properties"."module.x11.bell" = false;
    # The machine sends music to Bluetooth speakers and never plays as one itself (no a2dp_sink):
    # a speaker that can also send (Bose party mode) otherwise links up the wrong way round,
    # connected but no sound output.
    wireplumber.extraConfig."50-bluetooth-roles"."monitor.bluez.properties"."bluez5.roles" = [
      "a2dp_source"
      "bap_sink"
      "bap_source"
      "hfp_hf"
      "hfp_ag"
    ];
    # Bluetooth headphones win over every other output when connected.
    wireplumber.extraConfig."51-bluetooth-priority"."monitor.bluez.rules" = [
      {
        matches = [ { "node.name" = "~bluez_output.*"; } ];
        actions.update-props."priority.session" = 2000;
      }
    ];
  };

  hardware.bluetooth = {
    enable = true;
    powerOnBoot = true;
  };
  hardware.graphics.enable = true;

  environment.systemPackages = with pkgs; [
    kitty
    fontconfig # fc-list, for `font`
    matugen # `theme wall-palette`: a palette from the wallpaper
    imagemagick # wallpaper thumbnails in the settings window
    uxplay
    nautilus
    imv
    mpv
    zathura
    # TUI controllers opened from the bar
    btop
    bluetui
    impala
    wiremix
  ];
}
