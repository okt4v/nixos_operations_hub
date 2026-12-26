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
    # the calculator on the screen; needs boot files from your own one
    (pkgs.firebird-emu.overrideAttrs (old: {
      # a click on the calculator's screen goes where the mouse is
      patches = (old.patches or [ ]) ++ [ ../pkgs/firebird-emu-pointer.patch ];
      # 1.6 reads the CX II's hardware flags in the wrong byte order and so emulates
      # the wrong touchpad. Fixed upstream after 1.6: once this fails, drop it.
      postPatch = (old.postPatch or "") + ''
        substituteInPlace core/flash.cpp --replace-fail \
          '(d[3] << 24) | (d[2] << 16) | (d[1] << 8) | d[0]' \
          '(d[0] << 24) | (d[1] << 16) | (d[2] << 8) | d[3]'
      '';
    }))
  ];
}
