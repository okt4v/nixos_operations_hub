# Laptop power care. `energy` (bin/energy) reports and switches profiles.
{ config, pkgs, ... }:

let
  threshold = "/sys/class/power_supply/BAT0/charge_control_end_threshold";
in
{
  # No charge cap: always charge to 100%. A ThinkPad's firmware keeps a cap
  # set once (the 80% this module used to write) across reboots, so lift it at every boot.
  systemd.tmpfiles.rules = [ "w- ${threshold} - - - - 100" ];

  # `energy`'s time-left estimate is measured: one battery sample a minute.
  systemd.user.services.energy-log = {
    description = "Record a battery sample for energy";
    serviceConfig.Type = "oneshot";
    script = "${config.hub.dir}/bin/energy log";
    path = [
      pkgs.bash # the script's #!/usr/bin/env bash
      pkgs.coreutils
      pkgs.gawk
      pkgs.findutils
      pkgs.power-profiles-daemon # the charger changed: offer a profile (look plug)
      pkgs.libnotify
      pkgs.systemd
    ];
  };
  systemd.user.timers.energy-log = {
    wantedBy = [ "timers.target" ];
    timerConfig = {
      OnBootSec = "1min";
      OnUnitActiveSec = "1min";
    };
  };

  # `energy saver` stops idle heavy services and `energy balanced` starts
  # them again, without a password (only these units, only stop/start).
  security.sudo.extraRules = [
    {
      users = [ config.hub.user.name ];
      commands =
        map
          (c: {
            command = "/run/current-system/sw/bin/systemctl ${c}";
            options = [ "NOPASSWD" ];
          })
          (
            builtins.concatMap
              (u: [
                "stop ${u}"
                "start ${u}"
              ])
              [
                "docker.service"
                "ollama.service"
                "libvirtd.service"
              ]
          );
    }
  ];

  # The profile never follows the charger by itself: `energy log` (every minute) sees the change and
  # offers power-saver or balanced with a notification (look plug).
}
