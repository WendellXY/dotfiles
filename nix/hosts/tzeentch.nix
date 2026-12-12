{
  imports = [ (import ../profiles/workstation.nix true) ];
  nix.nixPath = [ "nixpkgs=flake:nixpkgs" ];
}
