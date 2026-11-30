{ osConfig, ... }:

{
  imports = [
    ./shell.nix
    ./desktop.nix
    ./palette.nix
    ./dev.nix
    ./apps.nix
    ./dirs.nix
    ./calendar.nix
    ./finance.nix
  ];

  home.username = osConfig.hub.user.name;
  home.homeDirectory = osConfig.hub.user.home;
  # weather and night read this (users/<name>.nix: weather)
  xdg.configFile."hub/weather.conf".text = with osConfig.hub.user.weather; ''
    lat=${lat}
    lon=${lon}
    name=${city}
  '';
  home.stateVersion = "26.05";
}
