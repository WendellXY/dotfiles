{ pkgs, ... }:
{
  imports = [ ../profiles/base.nix ];
  # Warp uses the pinned flake registry and has no root channels.
  nix.nixPath = [ "nixpkgs=flake:nixpkgs" ];
  # com.wendell.gateway-health calls /run/current-system/sw/bin/python3.
  environment.systemPackages = [
    pkgs.python3
    pkgs.rustup
  ];
}
