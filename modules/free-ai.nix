# OmniRoute: one local OpenAI-compatible address over the free tiers of the AI
# providers you connect on its page, http://127.0.0.1:20128 (feature `freeai`).
# `learn` sends its easy tasks there first (config/learn/router.py).
# Third-party code that holds your provider keys: this machine only, no host
# folders, and a pinned image. Update it by changing version and digest.
{ pkgs, ... }:

{
  virtualisation.docker.enable = true;
  virtualisation.oci-containers.backend = "docker";
  virtualisation.oci-containers.containers.omniroute = {
    # 3.8.55
    image = "cheaperinference/omniroute@sha256:b0cd40ffb2e86e392191585ee06674bf9cbe51b92069b273b00395e75c04ab4d";
    ports = [ "127.0.0.1:20128:20128" ];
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

  # a minute after boot, so that boot waits neither for docker nor the network
  systemd.timers.docker-omniroute = {
    wantedBy = [ "timers.target" ];
    timerConfig.OnActiveSec = "1min";
  };
}
