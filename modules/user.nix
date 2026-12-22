# The person who uses a host: their account, and everything personal the rest
# of the repo reads (git identity, ssh keys, mail servers, weather location).
# The values live in users/<name>.nix; a host picks one:
#   hub.user = import ../../users/<name>.nix;
# Modules read config.hub.user, home-manager modules osConfig.hub.user.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  inherit (lib) mkOption types;
  str =
    default: description:
    mkOption {
      inherit default description;
      type = types.str;
    };
  u = config.hub.user;
in
{
  options.hub.user = {
    name = mkOption {
      type = types.strMatching "[a-z_][a-z0-9_-]*";
      description = "Login name; the home directory is /home/<name>.";
    };
    fullName = str u.name "Full name, for the account and mail.";
    email = str "" "Main email address: git, mail and calendar login.";
    git = {
      name = str u.fullName "Name on git commits.";
      email = str u.email "Email on git commits.";
    };
    sshKeys = mkOption {
      type = types.listOf types.path;
      default = [ ];
      description = "Public keys that may log in: remote unlock at boot, the installer ISO.";
    };
    # feature `mail` and `calendar`; the password is the sops secret `icloud`
    mail = {
      imap = str "" "IMAP server host:port, e.g. imap.mail.me.com:993.";
      smtp = str "" "SMTP server host:port, e.g. smtp.mail.me.com:587.";
      sent = str "Sent" "Folder sent mail is copied to.";
      drafts = str "Drafts" "Drafts folder on the server.";
      trash = str "Trash" "Deleted mail folder on the server.";
      caldav = str "" "CalDAV URL for the calendar, e.g. https://caldav.icloud.com/.";
    };
    weather = {
      city = str "" "Name shown by the weather widget.";
      lat = str "48.21" "Latitude, decimal degrees (weather, night light).";
      lon = str "16.37" "Longitude, decimal degrees.";
    };
    home = mkOption {
      type = types.str;
      readOnly = true;
      default = "/home/${u.name}";
      description = "The home directory (derived from the name).";
    };
  };

  config = {
    programs.zsh.enable = true;
    # Home Manager's .zshrc runs compinit (home/shell.nix); the system one ran it a second time
    programs.zsh.enableGlobalCompInit = false;
    users.users.${u.name} = {
      isNormalUser = true;
      description = u.fullName;
      shell = pkgs.zsh;
      extraGroups = [
        "wheel"
        "video"
        "render"
        "input"
      ];
      # ponytail: first-boot password, change with `passwd`. The installer
      # sets the real one; a sops-managed hash could replace this later.
      initialPassword = "changeme";
    };
  };
}
