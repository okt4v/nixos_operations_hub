# The Ndless project's own SDK package: its ARM compiler, C library, SDL, zlib, freetype and tools.
# shortcut: a nightly, and they delete old ones. If the download is gone: the current name (…_amd64.deb) is on
# https://github.com/ndless-nspire/Ndless/releases/tag/nightly; change `version`, and `hash` to what nix then says.
{
  stdenv,
  fetchurl,
  dpkg,
  autoPatchelfHook,
  boost183,
  expat,
  gmp,
  libmpc,
  mpfr,
  ncurses,
  python313,
  zlib,
}:

stdenv.mkDerivation rec {
  pname = "ndless-sdk";
  version = "0.615.42304248532.1";
  src = fetchurl {
    url = "https://github.com/ndless-nspire/Ndless/releases/download/nightly/ndless-sdk_${version}_amd64.deb";
    hash = "sha256-1FxijOzPC9CoeMAZYEiRyq2EDTOrmsL7D12tXnOUjBM=";
  };
  nativeBuildInputs = [
    dpkg
    autoPatchelfHook
  ];
  buildInputs = [
    stdenv.cc.cc.lib
    boost183
    expat
    gmp
    libmpc
    mpfr
    ncurses
    python313 # for gdb
    zlib
  ];
  dontStrip = true; # the libraries are ARM code
  installPhase = ''
    mkdir -p $out/bin
    cp -r usr/lib usr/share $out/
    ln -s $out/lib/ndless-sdk/bin/{nspire-*,genzehn,make-prg,sdl-config} $out/lib/ndless-sdk/toolchain/install/bin/* $out/bin/
  '';
}
