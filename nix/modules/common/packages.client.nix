{ lib, pkgs, ... }:
{
  environment.systemPackages = [ pkgs.pngquant ] ++ lib.optional pkgs.stdenv.isDarwin pkgs.ice-bar;
}
