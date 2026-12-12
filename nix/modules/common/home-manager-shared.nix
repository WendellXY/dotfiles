{ username }:
{ ... }:

{
  home-manager = {
    useGlobalPkgs = true;
    useUserPackages = false;
    users.${username} = import ../../users/default.nix;
  };
}
