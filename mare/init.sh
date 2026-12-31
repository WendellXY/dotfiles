# Mare interactive initialization (~/.config/mare/init.sh)

# -------------------------------
# Shell Options & Terminal
# -------------------------------
shopt -s autocd
if [[ -t 1 ]] && command -v tabs >/dev/null 2>&1; then
  tabs -2 2>/dev/null
fi

# -------------------------------
# Editor & Environment
# -------------------------------
export EDITOR="nvim"
export VISUAL="nvim"
export FZF_DEFAULT_COMMAND='rg --files'
export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"

# -------------------------------
# PATH Configuration
# -------------------------------
if [[ "$(uname -sm)" == "Darwin arm64" ]]; then
  [[ -d "/opt/homebrew/bin" ]] && export PATH="/opt/homebrew/bin:$PATH"
  [[ -n "${GHOSTTY_BIN_DIR:-}" ]] && export PATH="$GHOSTTY_BIN_DIR:$PATH"
fi

[[ -d "/opt/homebrew/opt/rustup/bin" ]] && export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
export BUN_INSTALL="$HOME/.bun"
[[ -d "$BUN_INSTALL/bin" ]] && export PATH="$BUN_INSTALL/bin:$PATH"
[[ -d "$HOME/.cargo/bin" ]] && export PATH="$HOME/.cargo/bin:$PATH"
[[ -d "$HOME/.local/bin" ]] && export PATH="$HOME/.local/bin:$PATH"
[[ -d "$HOME/.gem/ruby/3.3.0/bin" ]] && export PATH="$HOME/.gem/ruby/3.3.0/bin:$PATH"

export npm_config_prefix="$HOME/.npm-global"
[[ -d "$HOME/.npm-global/bin" ]] && export PATH="$HOME/.npm-global/bin:$PATH"

# -------------------------------
# zoxide (`z` / `zi`) paired with Mare's async `on = "cd"` middleware
# -------------------------------
if command -v zoxide >/dev/null 2>&1; then
  z() {
    if [[ $# -eq 0 ]]; then
      builtin cd ~
    elif [[ $# -eq 1 && "$1" == "-" ]]; then
      builtin cd "${OLDPWD}"
    elif [[ $# -eq 1 && -d "$1" ]]; then
      builtin cd -- "$1"
    else
      local target
      target="$(command zoxide query --exclude "$PWD" -- "$@")" && builtin cd -- "$target"
    fi
  }

  zi() {
    local target
    target="$(command zoxide query --interactive -- "$@")" && builtin cd -- "$target"
  }

  __mare_z_complete() {
    local cur="${COMP_WORDS[COMP_CWORD]}"
    local dirs
    COMPREPLY=()
    if [[ -n "$cur" ]]; then
      dirs="$(command zoxide query -l -- "$cur" 2>/dev/null | head -n 20)"
    else
      dirs="$(command zoxide query -l 2>/dev/null | head -n 20)"
    fi
    if [[ -n "$dirs" ]]; then
      mapfile -t COMPREPLY <<< "$dirs"
    fi
  }

  complete -F __mare_z_complete -o nospace -- z
fi

# -------------------------------
# Atuin session ID (paired with Mare's async `after_exec` middleware & Ctrl-R keybinding)
# -------------------------------
if command -v atuin >/dev/null 2>&1; then
  if [[ -z "${ATUIN_SESSION:-}" || "${ATUIN_SHLVL:-}" != "$SHLVL" ]]; then
    ATUIN_SESSION="$(command atuin uuid)"
    export ATUIN_SESSION
    export ATUIN_SHLVL="$SHLVL"
  fi
fi
