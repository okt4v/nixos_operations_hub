# luna: Python and Lua scripts to TI-Nspire documents (.tns)
{
  stdenv,
  fetchFromGitHub,
  zlib,
  lib,
}:

stdenv.mkDerivation {
  pname = "luna";
  version = "2.1";
  src = fetchFromGitHub {
    owner = "ndless-nspire";
    repo = "Luna";
    rev = "a9924a9a968954eba9adcc161a58ac607f97ce8c";
    hash = "sha256-x/s3drSa0TC81SM+V7/WeQusDyY37OwToe+nEYyfdxA=";
  };
  buildInputs = [ zlib ];
  installFlags = [ "PREFIX=${placeholder "out"}/bin" ];
  meta.license = lib.licenses.mpl11;
}
