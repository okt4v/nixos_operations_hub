# System side of development: containers and running foreign binaries.
{
  config,
  pkgs,
  options,
  ...
}:

{
  virtualisation.docker.enable = true;
  # started by its socket at the first `docker`: at boot it waited for the network (~9 s)
  virtualisation.docker.enableOnBoot = false;
  users.users.${config.hub.user.name}.extraGroups = [ "docker" ];

  # Excalidraw on demand: `excalidraw-start` / `excalidraw-stop`.
  virtualisation.oci-containers = {
    backend = "docker";
    containers.excalidraw = {
      image = "excalidraw/excalidraw:latest";
      ports = [ "127.0.0.1:3002:80" ]; # this machine only: docker opens its ports past the firewall
      autoStart = false;
    };
  };

  # Local dev servers reachable from the LAN (phone testing).
  networking.firewall.allowedTCPPorts = [
    8000
    8080
  ];

  programs.appimage = {
    enable = true;
    binfmt = true;
  };

  # Lets prebuilt dynamic binaries run (uv-managed Pythons, npm globals,
  # claude). The extra libraries are the Electron runtime set.
  programs.nix-ld = {
    enable = true;
    libraries =
      options.programs.nix-ld.libraries.default
      ++ (with pkgs; [
        glib
        nspr
        nss
        at-spi2-core
        cups.lib
        dbus.lib
        cairo
        gtk3
        pango
        gdk-pixbuf
        libx11
        libxcomposite
        libxdamage
        libxext
        libxfixes
        libxrandr
        libxcb
        libxshmfence
        libgbm
        libdrm
        libGL
        expat
        libxkbcommon
        systemd
        alsa-lib
      ]);
  };
}
