# libnspire: talks to a TI-Nspire over USB (files, screenshots, OS). This revision has the CX II's screenshots.
{
  stdenv,
  fetchFromGitHub,
  autoreconfHook,
  pkg-config,
  libusb1,
  lib,
}:

stdenv.mkDerivation {
  pname = "libnspire";
  version = "unstable-2024-02-15";
  src = fetchFromGitHub {
    owner = "Vogtinator";
    repo = "libnspire";
    rev = "7d7d962ca49ff9017f6f146336c51ef7f2edf4e0";
    hash = "sha256-A+RZ0q31StmnEdbdUhpsPV1OnEZpH95XTR5w1GTI+eI=";
  };
  # a file larger than expected wrote past the buffer
  patches = [ ./libnspire-read-bounds.patch ];
  nativeBuildInputs = [
    autoreconfHook
    pkg-config
  ];
  buildInputs = [ libusb1 ];
  meta.license = lib.licenses.gpl3Plus;
}
