# The first boot of a fresh install (only in nixosConfigurations.<host>-base,
# see modules/workstation.nix): build the full system from the disk, then
# reboot into it. Shown on the first console; other consoles (Alt+F2) work
# meanwhile. If it fails, the console says why and the next boot tries again.
{ config, pkgs, ... }:

let
  host = config.networking.hostName;
  dir = config.hub.dir;
in
{
  systemd.services.hub-finish = {
    description = "Finish the ophub install: build the full system";
    wantedBy = [ "multi-user.target" ];
    wants = [ "network-online.target" ];
    after = [ "network-online.target" ];
    before = [ "getty@tty1.service" ]; # the login prompt waits until this is done
    restartIfChanged = false; # a switch of the base must not start the long build
    path = [
      config.nix.package
      pkgs.git
      pkgs.curl
      pkgs.systemd
      pkgs.btrfs-progs
      pkgs.util-linux
    ];
    serviceConfig = {
      Type = "oneshot";
      # the screen and the journal (journalctl -u hub-finish keeps the error)
      StandardOutput = "journal+console";
      StandardError = "journal+console";
    };
    script = ''
      printf '\033c' # clear the console (no ncurses in a service's PATH)
      echo "ophub NixOS: finishing the install."
      echo "Building the full system (${host}) from ${dir}. This downloads a few GB and"
      echo "takes a while; the machine restarts by itself when it is done."
      echo "Another console meanwhile: Alt+F2. Progress there: journalctl -fu hub-finish"
      echo
      # Building a whole desktop needs ~8 GB of memory (evaluation and
      # unpacking downloads); zram alone ran out in a 6 GB machine. A
      # temporary swapfile on the disk makes memory pressure slow, not fatal.
      swap=/var/lib/hub-finish.swap
      [ -e $swap ] || btrfs filesystem mkswapfile --size 8g $swap >/dev/null || true
      swapon $swap 2>/dev/null || true
      for _ in $(seq 90); do curl -sfI --max-time 5 https://cache.nixos.org >/dev/null && break; echo "waiting for the network..."; sleep 2; done
      # Evaluate first, in its own process, then build what it gave: nixos-rebuild
      # does both in one process and keeps the evaluation's ~4 GB through all the
      # downloads. path: also sees the installer's files git does not track yet.
      if drv=$(nix eval --raw "path:${dir}#nixosConfigurations.${host}.config.system.build.toplevel.drvPath") &&
        out=$(nix build --no-link --print-out-paths -L \
          --option max-substitution-jobs 2 --option http-connections 4 "$drv^*") &&
        nix-env -p /nix/var/nix/profiles/system --set "$out" &&
        "$out/bin/switch-to-configuration" boot; then
        swapoff $swap 2>/dev/null; rm -f $swap
        echo
        echo "Done. Restarting into the full system..."
        sleep 5
        systemctl reboot
      else
        echo
        echo "The build failed (above). Log in (Alt+F2), fix it or connect the network"
        echo "(iwctl), then: sudo systemctl start hub-finish, or just reboot."
        sleep 10
        exit 1
      fi
    '';
  };
}
