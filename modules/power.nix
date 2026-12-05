# Laptop power care. `energy` (bin/energy) reports and switches profiles.
{ config, pkgs, ... }:

let
  threshold = "/sys/class/power_supply/BAT0/charge_control_end_threshold";
in
{
  # Stop charging at 80% to slow battery wear. `hub charge full` lifts the
  # cap until the next boot.
  systemd.tmpfiles.rules = [ "w ${threshold} - - - - 80" ];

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
      commands = [
        # the charge cap, from the side panel (quick do charge): 80 or 100 on stdin
        {
          command = "/run/current-system/sw/bin/tee ${threshold}";
          options = [ "NOPASSWD" ];
        }
      ]
      ++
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

  # Follow the charger: power-saver on battery, balanced on AC. A mode or the
  # bar can still override it until the next plug event.
  services.udev.extraRules = ''
    SUBSYSTEM=="power_supply", ATTR{type}=="Mains", ATTR{online}=="0", RUN+="${pkgs.power-profiles-daemon}/bin/powerprofilesctl set power-saver"
    SUBSYSTEM=="power_supply", ATTR{type}=="Mains", ATTR{online}=="1", RUN+="${pkgs.power-profiles-daemon}/bin/powerprofilesctl set balanced"
  '';
}
