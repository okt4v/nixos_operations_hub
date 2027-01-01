# Local snapshots of /home (btrfs + snapper). The system itself needs none:
# NixOS generations already roll it back.
#   snapper -c home list          browse
#   /home/.snapshots/<n>/snapshot/<user>/...   copy a file back
{ config, lib, ... }:

let
  u = config.hub.user.name;
  h = config.hub.user.home;
in

{
  services.snapper = {
    snapshotInterval = "hourly";
    persistentTimer = true; # one right after boot when the machine was off at the full hour
    cleanupInterval = "1d";
    configs.home = {
      SUBVOLUME = "/home";
      ALLOW_USERS = [ u ];
      SYNC_ACL = true; # the user may read /home/.snapshots: `restore` copies from there
      TIMELINE_CREATE = true;
      TIMELINE_CLEANUP = true;
      TIMELINE_LIMIT_HOURLY = 24;
      TIMELINE_LIMIT_DAILY = 7;
      TIMELINE_LIMIT_WEEKLY = 4;
      TIMELINE_LIMIT_MONTHLY = 3;
      TIMELINE_LIMIT_YEARLY = 0;
    };
  };

  # Snapshots stop at subvolume boundaries, so big, replaceable or
  # constantly-churning directories get their own subvolume ("v") and stay
  # out. VM images additionally skip copy-on-write ("+C").
  systemd.tmpfiles.rules = [
    # First, so the rules below cannot create the home directory as root.
    "d ${h} 0700 ${u} users -"
    "d ${h}/tec 0755 ${u} users -"
    "v ${h}/tec/vm 0755 ${u} users -"
    "h ${h}/tec/vm - - - - +C"
    "v ${h}/dl 0755 ${u} users -"
    "v ${h}/.cache 0755 ${u} users -"
    "d ${h}/.local 0755 ${u} users -"
    "d ${h}/.local/share 0755 ${u} users -"
    "v ${h}/.local/share/Steam 0755 ${u} users -"
  ];

  # The plain test VM has no btrfs.
  virtualisation.vmVariant.services.snapper.configs = lib.mkForce { };
}
