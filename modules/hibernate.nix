# Hibernate: a swapfile the RAM is written to, so a flat battery or a long
# suspend no longer loses the session.
#   - lid / `menu power` suspend: suspend, after 2h hibernate
#   - battery critical: hibernate (was: hybrid sleep, which needs swap anyway)
# systemd (initrd too) stores where the image is in an EFI variable when it
# hibernates, so no resume= / resume_offset kernel parameters are needed.
# The swapfile is inside LUKS like everything else, and in /var/lib so it
# survives a fresh root (it is bind-kept there).
{ config, lib, ... }:

{
  options.hub.hibernate.swapSize = lib.mkOption {
    type = lib.types.int;
    default = 16 * 1024;
    description = ''
      Swapfile size in MiB. The kernel writes a compressed image of at most
      2/5 of RAM, so 16 GiB covers up to 40 GiB of RAM.
    '';
  };

  config = {
    swapDevices = [
      {
        device = "/var/lib/swapfile"; # created on first boot (btrfs mkswapfile)
        size = config.hub.hibernate.swapSize;
      }
    ];
    # zram (priority 5) stays the swap in use; the file is for hibernation
    systemd.sleep.settings.Sleep.HibernateDelaySec = "2h";
    services.logind.settings.Login.HandleLidSwitch = "suspend-then-hibernate";
    services.upower.criticalPowerAction = "Hibernate";

    # `hub vm` has an 8 GB disk
    virtualisation.vmVariant.swapDevices = lib.mkForce [ ];
  };
}
