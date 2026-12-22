# OmniRoute: one local OpenAI-compatible address over the free tiers of the AI
# providers you connect on its page, http://127.0.0.1:20128 (feature `freeai`).
# `learn` sends its easy tasks there first (config/learn/router.py).
# Third-party code that holds your provider keys: this machine only, no host
# folders, and a pinned image. Update it by changing version and digest.
# On demand: systemd listens on 20128 and starts the container at the first
# connection (learn, OpenCode, its page); 15 idle minutes later both stop again
# (it held half a gigabyte all day for a few requests).
{ pkgs, ... }:

{
  virtualisation.docker.enable = true;
  virtualisation.oci-containers.backend = "docker";
  virtualisation.oci-containers.containers.omniroute = {
    # 3.8.55
    image = "cheaperinference/omniroute@sha256:b0cd40ffb2e86e392191585ee06674bf9cbe51b92069b273b00395e75c04ab4d";
    ports = [ "127.0.0.1:20129:20128" ]; # behind the socket on 20128
    volumes = [ "omniroute-data:/app/data" ];
    environment.REQUIRE_API_KEY = "false"; # reachable from this machine only
    environmentFiles = [ "/var/lib/omniroute/env" ];
    extraOptions = [ "--memory=1500m" ];
    autoStart = false;
  };

  # its own secrets, made once on this machine
  systemd.services.omniroute-secrets = {
    requiredBy = [ "docker-omniroute.service" ];
    before = [ "docker-omniroute.service" ];
    serviceConfig.Type = "oneshot";
    script = ''
      umask 077
      mkdir -p /var/lib/omniroute
      [ -s /var/lib/omniroute/env ] && exit 0
      for n in JWT_SECRET API_KEY_SECRET STORAGE_ENCRYPTION_KEY; do
        echo "$n=$(${pkgs.openssl}/bin/openssl rand -hex 32)"
      done > /var/lib/omniroute/env
    '';
  };

  # the address everything uses: a socket that starts the proxy, which starts the container
  systemd.sockets.omniroute = {
    wantedBy = [ "sockets.target" ];
    listenStreams = [ "127.0.0.1:20128" ];
  };
  systemd.services.omniroute = {
    description = "OmniRoute on demand (socket proxy to the container)";
    requires = [ "docker-omniroute.service" ];
    after = [ "docker-omniroute.service" ];
    serviceConfig = {
      # the container takes a few seconds to answer; the first request waits for it
      ExecStartPre = pkgs.writeShellScript "omniroute-wait" ''
        for _ in $(seq 120); do
          ${pkgs.curl}/bin/curl -s -o /dev/null --max-time 1 http://127.0.0.1:20129/ && exit 0
          sleep 0.5
        done
        exit 1
      '';
      ExecStart = "${pkgs.systemd}/lib/systemd/systemd-socket-proxyd --exit-idle-time=15min 127.0.0.1:20129";
      DynamicUser = true;
    };
  };
  # stops with the proxy: nothing else needs it. docker run ends with 143 when it is stopped
  # (SIGTERM): a clean stop, not a failure (a switch while it ran restarted it, then stopped it)
  systemd.services.docker-omniroute = {
    unitConfig.StopWhenUnneeded = true;
    serviceConfig.SuccessExitStatus = [ "143" ];
  };
}
