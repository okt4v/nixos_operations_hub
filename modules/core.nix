# Base for every host: nix itself, boot, locale, the user.
{
  inputs,
  lib,
  pkgs,
  config,
  ...
}:

{
  imports = [
    inputs.nix-index-database.nixosModules.nix-index
    ./user.nix
  ];

  # Where this repo lives on an installed machine. Live-linked dotfiles and
  # `hub` resolve against it, so it is the one place to change the location.
  options.hub.dir = lib.mkOption {
    type = lib.types.str;
    default = "${config.hub.user.home}/tec/nix";
    defaultText = "<hub.user.home>/tec/nix";
    description = "Absolute path of the checked-out flake.";
  };

  # The host's feature flags (hosts/<host>/features.nix), for the few places
  # that need to ask instead of being a whole module.
  options.hub.features = lib.mkOption {
    type = lib.types.attrsOf lib.types.bool;
    default = { };
    description = "Feature flags of this host.";
  };

  options.hub.vmGl = lib.mkOption {
    type = lib.types.bool;
    default = true;
    description = "`hub vm`: give the VM a virgl GPU (needs one on the host).";
  };

  # The host's optional apps (hosts/<host>/apps.nix, catalog in home/apps.nix).
  options.hub.apps = lib.mkOption {
    type = lib.types.attrsOf lib.types.bool;
    default = { };
    description = "Optional apps of this host: name = on/off.";
  };

  # Keyboard layout (xkb names), for the console, the disk passphrase at boot,
  # sway and X apps alike. The installer asks for it.
  options.hub.keyboard = {
    layout = lib.mkOption {
      type = lib.types.str;
      default = "de";
      description = "xkb layout: de, us, gb, fr, ch, ...";
    };
    variant = lib.mkOption {
      type = lib.types.str;
      default = "nodeadkeys";
      description = "xkb variant, \"\" for the plain layout.";
    };
  };

  config = {
    nix.settings = {
      experimental-features = [
        "nix-command"
        "flakes"
      ];
      auto-optimise-store = true;
      trusted-users = [ "@wheel" ];
      # During a build, when less than 5 GiB are free, nix deletes unused
      # store paths until 20 GiB are free. Generations are never touched.
      min-free = 5 * 1024 * 1024 * 1024;
      max-free = 20 * 1024 * 1024 * 1024;
    };
    nixpkgs.config.allowUnfree = true;
    # Zotero is built on Firefox ESR 140, without security fixes since 2026-10-13. The exact version is
    # named on purpose: when it changes, look whether Zotero has moved on and this can go
    nixpkgs.config.permittedInsecurePackages = [ "firefox-esr-140-bin-unwrapped-140.17.0esr" ];

    # `nh os switch` shows a package diff before activating; clean replaces nix.gc.
    programs.nh = {
      enable = true;
      flake = config.hub.dir;
      clean = {
        enable = true;
        extraArgs = "--keep 10 --keep-since 14d";
      };
    };

    # `, tool` runs any package once without installing it.
    programs.nix-index-database.comma.enable = true;

    boot.loader.systemd-boot = {
      enable = true;
      configurationLimit = 10;
    };
    boot.loader.timeout = lib.mkDefault 3; # any key holds the menu (Windows, an older generation)
    boot.loader.efi.canTouchEfiVariables = true;

    time.timeZone = lib.mkDefault "Europe/Vienna"; # the installer may set another per host
    # English, but European where it shows: weeks start on Monday (calendars, the side panel's
    # calendar), 24-hour clock, day before month, A4 paper (printing), metric units
    i18n.extraLocaleSettings = lib.mkDefault {
      LC_TIME = "en_GB.UTF-8";
      LC_PAPER = "en_GB.UTF-8";
      LC_MEASUREMENT = "en_GB.UTF-8";
    };
    services.xserver.xkb = {
      inherit (config.hub.keyboard) layout variant;
      options = "caps:escape";
    };
    # sway (config/sway/input.conf sets no layout) reads these
    environment.sessionVariables = {
      XKB_DEFAULT_LAYOUT = config.hub.keyboard.layout;
      XKB_DEFAULT_VARIANT = config.hub.keyboard.variant;
      XKB_DEFAULT_OPTIONS = "caps:escape";
    };
    console = {
      useXkbConfig = true; # the console keymap follows the xkb layout
      earlySetup = true;
    };

    zramSwap.enable = true;

    # nvim is the editor everywhere, also for what is not started from zsh (NixOS sets EDITOR=nano otherwise)
    environment.variables = {
      EDITOR = "nvim";
      VISUAL = "nvim";
    };

    environment.systemPackages = with pkgs; [
      git
      # nixpkgs' nvim comes with its Python provider off (loaded_python3_provider=0), so molten-nvim
      # never ran; on, nvim uses the Python of home/dev.nix (pynvim, jupyter: options.lua points there)
      (neovim.override { withPython3 = true; })
      wget
      just
    ];

    # Never changes after the first install of a host.
    system.stateVersion = "26.05";
  };
}
