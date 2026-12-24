# Network trust. On wifi networks not listed in `hub.net.trusted` local sharing
# (AirPlay, LocalSend discovery, phone link) is stopped. The VPN is forced only in
# `mode travel`; with no mode Mullvad stays off.
# With an empty list this does nothing, so nothing changes until you opt in:
#   hub.net.trusted = [ "home-ssid" "school-ssid" ];
# `mode travel` forces the untrusted behaviour (and the VPN) everywhere.
{
  config,
  lib,
  pkgs,
  ...
}:

let
  trusted = config.hub.net.trusted;
  trust = pkgs.writeShellApplication {
    name = "net-trust";
    runtimeInputs = with pkgs; [
      iwd
      gawk
      mullvad
      systemd
      procps
      iptables
      coreutils
      util-linux # flock
    ];
    text = ''
      # net-trust [untrusted|auto|event] — apply the policy for the current network
      #   untrusted   whatever the wifi, with the VPN forced, until `auto` (mode travel)
      #   auto        by the wifi's name again
      #   event       an address came or went: the policy as it stands. An address event must never end
      #               `untrusted`: the VPN's own interface sends one the moment it connects
      # /run/net-trust-forced is mode travel's, /run/net-trust-hack the hack profile's (modules/hack.nix)
      forced() { [ -e /run/net-trust-forced ] || [ -e /run/net-trust-hack ]; }
      exec 9>/run/net-trust.lock
      flock 9 # an event and a change of mode at the same time
      case "''${1:-auto}" in
        untrusted) touch /run/net-trust-forced ;;
        auto) rm -f /run/net-trust-forced ;;
        event) ;;
        *) echo "usage: net-trust [untrusted|auto|event]" >&2; exit 1 ;;
      esac
      # iwd may not be up yet (boot): then there is no network to judge either
      ssid=$(iwctl station wlan0 show 2>/dev/null | awk '/Connected network/ { $1=$2=""; sub(/^ +/, ""); sub(/ +$/, ""); print }') || ssid=
      state=untrusted mode=forced
      if ! forced; then
        mode=auto
        while IFS= read -r t; do [ "$ssid" != "$t" ] || state=trusted; done < ${pkgs.writeText "trusted-wifi" (lib.concatLines trusted)}
        [ -n "$ssid" ] || state=trusted # wired or offline: nothing to protect against
      fi
      # address events come every few minutes (IPv6 lifetimes) and change nothing
      if [ "''${1:-auto}" = event ] && [ "$(cat /run/net-trust-key 2>/dev/null)" = "$mode $state $ssid" ]; then exit 0; fi
      rm -f /run/net-trust-key # written again at the end: a run that was cut short is repeated
      # dev servers (dev.nix, 8000 and 8080) are for your phone at home, and
      # phone link (KDE Connect): no pairing offers to strangers. Its ports are closed on
      # the wifi, both ways, and so is mDNS; the daemon runs on and is back at home
      for ipt in iptables ip6tables; do
        for rule in "INPUT -i wlan0 -p tcp --dport 1714:1764" "INPUT -i wlan0 -p udp --dport 1714:1764" \
          "OUTPUT -o wlan0 -p tcp --dport 1714:1764" "OUTPUT -o wlan0 -p udp --dport 1714:1764" \
          "OUTPUT -o wlan0 -p udp --dport 5353" \
          "INPUT -i wlan0 -p tcp --dport 8000" "INPUT -i wlan0 -p tcp --dport 8080"; do
          read -ra r <<< "$rule"
          while "$ipt" -w -D "''${r[@]}" -j DROP 2>/dev/null; do :; done
          [ "$state" = trusted ] || "$ipt" -w -I "''${r[@]}" -j DROP || true
        done
      done
      # the VPN is forced only by mode travel and the hack profile; with neither it is
      # off, also on untrusted wifi. Leaving travel, or the first run after boot (Mullvad
      # may auto-connect), disconnects it; otherwise a VPN you turned on yourself stays on.
      if [ "$mode" = forced ]; then
        mullvad lockdown-mode set on || true
        mullvad connect || true
        touch /run/net-trust-vpn
      elif [ -e /run/net-trust-vpn ] || [ ! -e /run/net-trust ]; then
        mullvad lockdown-mode set off || true
        mullvad disconnect || true
        rm -f /run/net-trust-vpn
      fi
      if [ "$state" = trusted ]; then
        systemctl start avahi-daemon.socket avahi-daemon.service || true
      else
        systemctl stop avahi-daemon.socket avahi-daemon.service || true
        pkill -x uxplay || true # AirPlay: its firewall ports stay open, nothing listens
      fi
      echo "$state" > /run/net-trust
      echo "$mode $state $ssid" > /run/net-trust-key
    '';
  };
in
{
  options.hub.focus.sites = lib.mkOption {
    type = lib.types.listOf lib.types.str;
    default = [
      "youtube.com"
      "reddit.com"
      "x.com"
      "twitter.com"
      "instagram.com"
      "tiktok.com"
      "twitch.tv"
      "netflix.com"
    ];
    description = "Domains unreachable during a `focus` block.";
  };

  options.hub.net.trusted = lib.mkOption {
    type = lib.types.listOf lib.types.str;
    default = [ ];
    description = "Wifi SSIDs considered safe.";
  };

  config = {
    services.mullvad-vpn.enable = true;
    # boot does not wait for an address (Mullvad would, through network-online: ~9 s)
    networking.dhcpcd.wait = "background";

    # Homelab mesh. Log in once with `sudo tailscale up`; `hp` lists the hosts.
    services.tailscale.enable = true;
    # the user may turn it on and off without sudo (`hub ssh` asks when a machine needs it)
    services.tailscale.extraSetFlags = [ "--operator=${config.hub.user.name}" ];
    environment.systemPackages = [ trust ];

    # Tailscale beside Mullvad: Mullvad's firewall drops everything outside its tunnel,
    # and Tailscale's DNS (100.100.100.100) with it, so turning Tailscale on broke every
    # name lookup. Marking tailnet traffic with Mullvad's split-tunnel marks lets it pass;
    # all other traffic still goes through the VPN.
    systemd.services.mullvad-tailscale = {
      description = "Let Tailscale traffic past the Mullvad firewall";
      wantedBy = [ "multi-user.target" ];
      after = [ "mullvad-daemon.service" ];
      serviceConfig = {
        Type = "oneshot";
        RemainAfterExit = true;
        ExecStart = "${pkgs.nftables}/bin/nft -f ${pkgs.writeText "mullvad-tailscale.nft" ''
          table inet mullvad-tailscale
          delete table inet mullvad-tailscale
          table inet mullvad-tailscale {
            chain outgoing {
              type route hook output priority -100; policy accept;
              ip daddr 100.64.0.0/10 ct mark set 0x00000f41 meta mark set 0x6d6f6c65
              ip6 daddr fd7a:115c:a1e0::/48 ct mark set 0x00000f41 meta mark set 0x6d6f6c65
            }
            chain incoming {
              type filter hook input priority -100; policy accept;
              iifname "tailscale0" ct mark set 0x00000f41
              ip saddr 100.64.0.0/10 ct mark set 0x00000f41
            }
          }
        ''}";
        ExecStop = "${pkgs.nftables}/bin/nft delete table inet mullvad-tailscale";
      };
    };

    # Re-evaluate whenever an address appears or disappears.
    systemd.services.net-trust = lib.mkIf (trusted != [ ]) {
      description = "Apply network trust policy on network changes";
      wantedBy = [ "multi-user.target" ];
      after = [ "mullvad-daemon.service" ];
      serviceConfig = {
        Restart = "always";
        RestartSec = 2;
      };
      script = ''
        ${trust}/bin/net-trust event || true
        ${pkgs.iproute2}/bin/ip -o monitor address | while read -r _; do
          while read -r -t 1 _; do :; done # a connection sends several at once: one look for all
          ${trust}/bin/net-trust event || true
        done
      '';
    };

    # While active, a hosts file that sends the focus sites nowhere is mounted
    # over /etc/hosts. `focus` starts and stops it.
    systemd.services.focus-block =
      let
        blocked = pkgs.writeText "focus-sites" (
          lib.concatMapStrings (d: "0.0.0.0 ${d} www.${d}\n:: ${d} www.${d}\n") config.hub.focus.sites
        );
        hosts =
          pkgs.runCommand "focus-hosts" { }
            "cat ${config.environment.etc.hosts.source} ${blocked} > $out";
      in
      {
        description = "Block distracting sites (focus)";
        serviceConfig = {
          Type = "oneshot";
          RemainAfterExit = true;
          ExecStart = "${pkgs.util-linux}/bin/mount --bind ${hosts} /etc/hosts";
          ExecStop = "${pkgs.util-linux}/bin/umount /etc/hosts";
        };
      };

    # `mode travel` may flip the policy without a password.
    security.sudo.extraRules = [
      {
        users = [ config.hub.user.name ];
        commands = [
          {
            command = "${trust}/bin/net-trust";
            options = [ "NOPASSWD" ];
          }
          {
            command = "/run/current-system/sw/bin/systemctl start focus-block";
            options = [ "NOPASSWD" ];
          }
          {
            command = "/run/current-system/sw/bin/systemctl stop focus-block";
            options = [ "NOPASSWD" ];
          }
        ];
      }
    ];
  };
}
