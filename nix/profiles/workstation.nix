isDarwin:
{ lib, ... }:
{
  imports = [
    ./base.nix
    ../modules/common/development.nix
    ../modules/common/media.nix
  ]
  ++ lib.optionals isDarwin [ ../modules/darwin/development.nix ];
}
