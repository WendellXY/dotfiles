{
  config,
  lib,
  pkgs,
  ...
}:
{
  options.dotfiles.manageGh = lib.mkEnableOption "Nix-managed GitHub CLI" // {
    default = true;
  };
  config.environment.systemPackages =
    with pkgs;
    [
      atuin
      bat
      delta
      eza
      fastfetch
      fd
      fzf
      git
      jq
      neovim
      ripgrep
      starship
      tldr
      tmux
      tree-sitter
      vivid
      yazi
      zoxide
      zsh-autosuggestions
      zsh-completions
      zsh-history-substring-search
      zsh-syntax-highlighting
    ]
    ++ lib.optional config.dotfiles.manageGh gh;
}
