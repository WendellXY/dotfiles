isDarwin:
{ lib, ... }:
{
  imports = [
    (import ./workstation.nix isDarwin)
    ../modules/common/fonts.nix
    ../modules/common/packages.client.nix
  ]
  ++ lib.optionals isDarwin [
    ../modules/darwin/homebrew.client.nix
    ../modules/darwin/preferences.nix
  ];
}
