{
  imports = [ (import ../profiles/workstation.nix true) ];
  # Keep the authenticated /usr/local/bin/gh and existing Cargo toolchain.
  dotfiles.manageGh = false;
  dotfiles.manageRust = false;
}
