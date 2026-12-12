{ lib, pkgs, ... }:
{
  environment.systemPackages =
    with pkgs;
    [
      opencode
      pngquant
    ]
    ++ lib.optional pkgs.stdenv.isDarwin ice-bar;
}
