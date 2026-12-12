{ pkgs, ... }:
{
  environment.systemPackages = with pkgs; [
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
    gh
  ];
}
