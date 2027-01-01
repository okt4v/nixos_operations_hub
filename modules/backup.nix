# Off-machine backups with restic. Both targets are off until they exist:
#   hub.backup.external.enable = true;   USB drive, run by hand: `hub bak`
#   hub.backup.homelab.enable  = true;   server over SSH, daily
#   hub.backup.cloud.enable    = true;   cloud storage, daily; the repository
#     URL is the secret `restic-cloud-repo` (e.g. b2:bucket:/dev-hub or
#     s3:https://host/bucket) and its credentials, as VAR=value lines, the
#     secret `restic-cloud-env` (e.g. B2_ACCOUNT_ID=..., B2_ACCOUNT_KEY=...)
# The repository password is the sops secret `restic` (see modules/secrets.nix).
{ config, lib, pkgs, ... }:

let
  cfg = config.hub.backup;
  home = config.hub.user.home;
  # every target: note the last good run in /var/lib/hub-backup/<name> (systemd forgets it at a reboot;
  # `health` and `hub status` read it). Exit 3 = saved, but some file vanished or was unreadable.
  # The daily ones try again until the server answers (no network yet, homelab off).
  unit = name: daily: {
    postStart = "touch /var/lib/hub-backup/${name}";
    serviceConfig = {
      StateDirectory = "hub-backup";
      SuccessExitStatus = 3;
    }
    // lib.optionalAttrs daily {
      Restart = "on-failure";
      RestartSec = "15min";
    };
  };
  common = {
    paths = [ home ];
    exclude = [
      "${home}/.cache"
      "${home}/.gvfs" # a FUSE mount that root cannot read
      "${home}/dl"
      "${home}/tec/vm"
      "${home}/vlt" # the mounted vault; its ciphertext in dat/vlt IS backed up
      "${home}/.local/share/Steam"
      "${home}/.local/share/containers"
      "**/node_modules"
      "**/.venv"
      "**/.direnv"
      "**/target"
    ];
    passwordFile = config.sops.secrets.restic.path;
    initialize = true;
    pruneOpts = [
      "--keep-daily 7"
      "--keep-weekly 4"
      "--keep-monthly 6"
    ];
  };
in
{
  options.hub.backup = {
    external = {
      enable = lib.mkEnableOption "restic backup to an external drive";
      repo = lib.mkOption {
        type = lib.types.str;
        default = "/run/media/${config.hub.user.name}/bak/restic";
        defaultText = "/run/media/<user>/bak/restic";
        description = "Repository path on the mounted drive (label the filesystem `bak`).";
      };
    };
    homelab = {
      enable = lib.mkEnableOption "daily restic backup to a homelab server";
      repo = lib.mkOption {
        type = lib.types.str;
        example = "sftp:nas:/srv/restic/dev-hub";
        default = throw "backupHomelab is on: set hub.backup.homelab.repo (e.g. \"sftp:nas:/srv/restic/<host>\") in hosts/<host>/default.nix.";
        defaultText = "none; set it";
        description = "restic repository URL on the server.";
      };
    };
    cloud.enable = lib.mkEnableOption "daily restic backup to cloud storage";
  };

  config = lib.mkIf (cfg.external.enable || cfg.homelab.enable || cfg.cloud.enable) {
    sops.secrets.restic = { };
    sops.secrets.restic-cloud-repo = lib.mkIf cfg.cloud.enable { };
    sops.secrets.restic-cloud-env = lib.mkIf cfg.cloud.enable { };

    # Once a month: restore a random file from the newest snapshot and from each
    # backup, compare (bin/restore-test). The result is in
    # ~/.local/state/hub/restore-test; `health` says so when it failed or is old.
    systemd.services.restore-test = {
      description = "Restore test: a random file from each backup";
      path = [ pkgs.coreutils pkgs.findutils pkgs.gnugrep pkgs.gawk pkgs.sudo "/run/current-system/sw" ];
      environment = {
        USER = config.hub.user.name;
        HOME = home;
      };
      serviceConfig = {
        Type = "oneshot";
        ExecStart = "${config.hub.dir}/bin/restore-test";
      };
    };
    systemd.timers.restore-test = {
      wantedBy = [ "timers.target" ];
      timerConfig = {
        OnCalendar = "monthly";
        Persistent = true;
        RandomizedDelaySec = "6h";
      };
    };

    systemd.services.restic-backups-external = lib.mkIf cfg.external.enable (unit "external" false);
    systemd.services.restic-backups-homelab = lib.mkIf cfg.homelab.enable (unit "homelab" true);
    systemd.services.restic-backups-cloud = lib.mkIf cfg.cloud.enable (unit "cloud" true);

    services.restic.backups = {
      external = lib.mkIf cfg.external.enable (
        common
        // {
          repository = cfg.external.repo;
          timerConfig = null; # only when the drive is plugged in and you ask
        }
      );
      homelab = lib.mkIf cfg.homelab.enable (
        common
        // {
          repository = cfg.homelab.repo;
          timerConfig = {
            OnCalendar = "daily";
            Persistent = true;
            RandomizedDelaySec = "1h";
          };
        }
      );
      cloud = lib.mkIf cfg.cloud.enable (
        common
        // {
          repositoryFile = config.sops.secrets.restic-cloud-repo.path;
          environmentFile = config.sops.secrets.restic-cloud-env.path;
          timerConfig = {
            OnCalendar = "daily";
            Persistent = true;
            RandomizedDelaySec = "1h";
          };
        }
      );
    };
  };
}
