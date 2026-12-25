# `nspire` (feature nspire): a TI-Nspire CX II over USB. No udev rule: systemd's
# hwdb knows the calculator (ID_PDA) and gives it to whoever is logged in.
{ pkgs, ... }:

let
  libnspire = pkgs.callPackage ../pkgs/libnspire.nix { };
in
{
  environment.systemPackages = [
    (pkgs.writeShellScriptBin "nspire-python" ''
      export NSPIRE_LIB=${libnspire}/lib/libnspire.so
      exec ${pkgs.python3}/bin/python3 "$@"
    '')
    (pkgs.callPackage ../pkgs/luna.nix { }) # scripts to .tns documents
    pkgs.firebird-emu # the calculator on the screen; needs boot files from your own one
  ];
}
