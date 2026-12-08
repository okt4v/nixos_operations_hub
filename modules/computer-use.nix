# `computer` (feature computeruse): what it needs from the system.
{ pkgs, ... }:

{
  # the accessibility bus, through which `computer ui` reads buttons and fields by name.
  # Programs find it when they start, so log in again after the first switch.
  services.gnome.at-spi2-core.enable = true;
  environment.sessionVariables = {
    QT_LINUX_ACCESSIBILITY_ALWAYS_ON = "1";
    GNOME_ACCESSIBILITY = "1";
  };

  # stops Claude when you touch mouse or keyboard
  systemd.services.hub-input = {
    description = "Time of the last keyboard or mouse use, for `computer`";
    wantedBy = [ "multi-user.target" ];
    serviceConfig = {
      ExecStart = "${pkgs.python3}/bin/python3 ${./computer-input.py}";
      Restart = "on-failure";
      DynamicUser = true;
      SupplementaryGroups = [ "input" ];
      RuntimeDirectory = "hub-input";
      RuntimeDirectoryMode = "0755";
      UMask = "0022";
      DevicePolicy = "closed";
      DeviceAllow = "char-input r";
      PrivateNetwork = true;
      ProtectHome = true;
      ProtectSystem = "strict";
    };
  };
}
