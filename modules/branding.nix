# The name and the logo (logo/, pkgs/ophub-logo.nix) wherever the system shows
# them before the desktop: os-release (and so the boot menu, the console's
# greeting, fastfetch), the icon "ophub", the boot splash (feature `splash`).
# Every host has it (flake.nix), the installer too.
{ pkgs, ... }:

let
  logo = pkgs.callPackage ../pkgs/ophub-logo.nix { };
in
{
  # the ID stays "nixos" for tools that check it
  system.nixos.distroName = "ophub NixOS";
  system.nixos.extraOSReleaseArgs.LOGO = "ophub";
  environment.systemPackages = [ logo ];
  # under the spinner, while the firmware's logo shows above it
  boot.plymouth.logo = "${logo}/share/ophub/boot.png";
}
