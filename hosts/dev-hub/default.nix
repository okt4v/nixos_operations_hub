# dev-hub: ThinkPad E16 Gen 2. A host is its imports plus its hardware quirks.
{ config, pkgs, ... }:

{
  imports = [
    ./hardware.nix
    (import ../../modules/workstation.nix (import ./features.nix))
  ];

  hub.user = import ../../users/oktav.nix;
  hub.disk = "/dev/nvme0n1";
  hub.dualBoot = { enable = true; esp = "/dev/disk/by-uuid/C280-ABA5"; };
  hub.apps = import ./apps.nix;
  # Daily backup to ideapadhl (homelab), over Tailscale. The key can only move files in that one folder
  # (its /etc/nixos/laptop-backup.nix). The password (secret `restic`) is also on thinkcenterhl:
  # /etc/secrets/dev-hub-restic.pass, for when this laptop is gone.
  hub.backup.homelab.repo = "sftp:laptop-backup@100.122.115.95:/dev-hub";
  sops.secrets.homelab-backup-key = { };
  services.restic.backups.homelab.extraOptions = [
    "sftp.args='-i ${config.sops.secrets.homelab-backup-key.path} -o IdentitiesOnly=yes -o BatchMode=yes'"
  ];
  programs.ssh.knownHosts.ideapadhl = {
    hostNames = [ "100.122.115.95" ];
    publicKey = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIIIyhzbkNv/TSlN8SaJ3wQmus7O7ot8aMxc6ePxuIyw7";
  };
  hub.net.trusted = [ "Opal" "amkiekeberg" ]; # wifi without the VPN

  # ── Wifi ─────────────────────────────────────────────────────────────────
  # rtw89 (RTL8852CE) drops/reconnects randomly with power save on. With
  # LPS off it still stalled ("timed out to flush queues": still associated,
  # nothing sent, then a drop), on Opal mostly: PCIe ASPM L1/L1ss is the known
  # trigger on this card, so the PCIe link stays awake too. `wifiwatch` logs
  # any stall that is left.
  boot.extraModprobeConfig = ''
    options rtw89_core disable_ps_mode=1
    options rtw89_pci disable_aspm_l1=1 disable_aspm_l1ss=1 disable_clkreq=1
  '';

  # Only advertise AirPlay on real NICs, otherwise avahi also publishes the
  # docker/libvirt bridge IPs and clients try those unroutable addresses.
  services.avahi.allowInterfaces = [
    "wlan0"
    "enp2s0"
  ];

  # ── Audio ────────────────────────────────────────────────────────────────
  # Prefer the HDMI output of this machine's GPU over the internal speakers.
  services.pipewire.wireplumber.extraConfig."50-hdmi-priority"."monitor.alsa.rules" = [
    {
      matches = [ { "node.name" = "~alsa_output.pci-0000_04_00.1.*"; } ];
      actions.update-props."priority.session" = 1100;
    }
  ];

  # The mic-mute LED doesn't track mute state on its own: the AMD ACP mic has
  # no hardware mute switch, PipeWire mutes in software, so the kernel's LED
  # trigger never fires (alsa-project/alsa-ucm-conf#100). Disable the dead
  # trigger and let config/sway/scripts/micmute-led-sync.sh drive the LED.
  services.udev.extraRules = ''
    ACTION=="add", SUBSYSTEM=="leds", KERNEL=="platform::micmute", RUN+="${pkgs.writeShellScript "micmute-led-setup" ''
      echo none > "/sys/class/leds/$1/trigger"
      chgrp input "/sys/class/leds/$1/brightness"
      chmod g+w "/sys/class/leds/$1/brightness"
    ''} %k"
  '';

  # ── GPU ──────────────────────────────────────────────────────────────────
  # OpenCL/HIP for the Radeon 680M. It (gfx1035) isn't on ROCm's allowlist;
  # the override makes Blender's HIP backend and ollama accept it.
  hardware.graphics.extraPackages = with pkgs; [
    rocmPackages.clr
    rocmPackages.clr.icd
  ];
  environment.sessionVariables.HSA_OVERRIDE_GFX_VERSION = "10.3.0";
}
