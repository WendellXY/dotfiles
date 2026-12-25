{ pkgs, ... }:
{
  imports = [ ../profiles/base.nix ];
  # com.wendell.gateway-health calls /run/current-system/sw/bin/python3.
  environment.systemPackages = [
    pkgs.python3
    pkgs.rustup
  ];
}
