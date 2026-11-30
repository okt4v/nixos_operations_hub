# The disk itself: btrfs checksums every block, a monthly scrub reads them all
# back so a bad sector shows up while the backups are still good; smartd
# watches the SSD's own health counters. Both report to `hub health` and,
# for smartd, a desktop notification.
{ lib, ... }:

{
  services.btrfs.autoScrub = {
    enable = true;
    interval = "monthly";
  };

  services.smartd = {
    enable = true;
    # keep running without SMART devices (VMs) instead of failing the unit
    extraOptions = [
      "-q"
      "never"
    ];
    notifications.systembus-notify.enable = true; # one user: no DoS concern
  };

  # The plain test VM has no btrfs (and the scrub asserts there is one).
  virtualisation.vmVariant.services.btrfs.autoScrub.enable = lib.mkForce false;
}
