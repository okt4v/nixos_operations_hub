# Spotify as a Wayland window. Under XWayland a floating window may place itself,
# and Spotify did after some songs: it jumped to the monitor at 0,0.
{
  spotify,
  symlinkJoin,
  makeWrapper,
}:

symlinkJoin {
  name = "spotify-wayland";
  paths = [ spotify ];
  nativeBuildInputs = [ makeWrapper ];
  postBuild = "wrapProgram $out/bin/spotify --set NIXOS_OZONE_WL 1";
}
