# Small optional features, one flag each (hosts/<host>/features.nix).
{
  config,
  lib,
  pkgs,
  ...
}:

let
  f = config.hub.features;
  on = name: f.${name} or false;
in
{
  config = lib.mkMerge [
    # `hub firmware`: BIOS and device firmware updates from LVFS
    (lib.mkIf (on "firmware") { services.fwupd.enable = true; })

    # Kill the hungriest process before the machine freezes when RAM runs out
    (lib.mkIf (on "oom") {
      services.earlyoom = {
        enable = true;
        enableNotifications = true;
      };
    })

    # The clock follows where you are (location via geoclue)
    (lib.mkIf (on "timezone") {
      services.automatic-timezoned.enable = true;
      time.timeZone = lib.mkForce null;
    })

    # `night`: warmer screen; `night auto` follows the sun
    (lib.mkIf (on "nightlight") { environment.systemPackages = [ pkgs.wlsunset ]; })

    # `distrobox`: other distributions as containers sharing your home
    (lib.mkIf (on "boxes") { environment.systemPackages = [ pkgs.distrobox ]; })

    # Notifications when the battery is low or critical (mako drops its others: charger in/out,
    # charging, full; see bin/theme). -s: not the state it finds at login
    # `wifiwatch`: logs when wifi says connected but the gateway stops answering
    (lib.mkIf (on "wifiwatch") {
      systemd.user.services.wifiwatch = {
        description = "Log wifi stalls (connected, no traffic)";
        wantedBy = [ "default.target" ];
        script = "${config.hub.dir}/bin/wifiwatch run";
        path = [
          pkgs.iputils # ping (unprivileged ICMP, no wrapper)
          pkgs.bash
          pkgs.coreutils
          pkgs.gawk
          pkgs.gnused
          pkgs.gnugrep
          pkgs.iproute2
          pkgs.iwd
          pkgs.systemd
          pkgs.getent
        ];
        serviceConfig.Restart = "always";
      };
    })

    (lib.mkIf (on "batteryAlert") {
      home-manager.users.${config.hub.user.name}.services.poweralertd = {
        enable = true;
        extraArgs = [ "-s" ];
      };
    })
  ];
}
