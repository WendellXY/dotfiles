# -------------------------------
# Zsh Options
# -------------------------------
setopt AUTO_CD                      # Automatically change directories
setopt INTERACTIVE_COMMENTS         # Allow comments (#) in interactive mode
setopt HIST_FCNTL_LOCK              # Lock history file during writes
setopt HIST_IGNORE_ALL_DUPS         # Ignore duplicate commands in history
setopt SHARE_HISTORY                # Share history across sessions
unsetopt AUTO_REMOVE_SLASH          # Keep trailing slashes on paths
unsetopt HIST_EXPIRE_DUPS_FIRST     # Don't prioritize duplicates for removal
unsetopt EXTENDED_HISTORY           # Disable timestamps in history
bindkey -v                          # Use vi keybindings
bindkey -M viins '^?' backward-delete-char
bindkey -M viins '^H' backward-delete-char
bindkey -M viins '^W' backward-kill-word
bindkey -M viins '^U' backward-kill-line
source "$ZDOTDIR/alias.zsh"         # Load custom aliases
source "$ZDOTDIR/cursor_mode.zsh"   # Load cursor mode settings
# -------------------------------
# PATH Configuration
# -------------------------------
if [[ "$(uname -sm)" == "Darwin arm64" ]]; then
  # Homebrew (added before user/rustup bins so they take precedence)
  export PATH="/opt/homebrew/bin:$PATH"
  # Ghostty CLI
  [[ -n "${GHOSTTY_BIN_DIR:-}" ]] && export PATH="$GHOSTTY_BIN_DIR:$PATH"
fi

export PATH="/opt/homebrew/opt/rustup/bin:$PATH"
export BUN_INSTALL="$HOME/.bun"
export PATH="$BUN_INSTALL/bin:$PATH"
export PATH="$HOME/.cargo/bin:$PATH"
export PATH="$HOME/.local/bin:$PATH"

# Ruby gem
export PATH="$HOME/.gem/ruby/3.3.0/bin:$PATH"

# -------------------------------
# Zsh Autoload and Plugins
# -------------------------------
# Autoload functions and modules
fpath=("$ZDOTDIR/completions" "$ZSHAREDIR/zsh-completions" $fpath)
if (( $+commands[brew] )); then
  _brew_share="$(brew --prefix)/share"
  fpath=("$_brew_share/zsh-abbr" "$_brew_share/zsh-completions" "$_brew_share/zsh/site-functions" $fpath)
fi
autoload -Uz compinit
_zcompdir="${XDG_CACHE_HOME:-$HOME/.cache}/zsh"
[[ -d "$_zcompdir" ]] || mkdir -p "$_zcompdir"
_zcompdump="$_zcompdir/zcompdump"
if [[ -s "$_zcompdump" ]] && () { (( $# )) } "$_zcompdump"(N.mh-24); then
  compinit -C -d "$_zcompdump"
else
  # Unless something changed, this leaves the date of the file as it is.
  compinit -d "$_zcompdump" && touch "$_zcompdump"
fi
unset _zcompdir _zcompdump
if (( $+commands[senate] )); then
  source <(senate setup completions zsh)
fi
zmodload zsh/complist                 # Enhanced completion features
autoload -Uz edit-command-line        # Command line editor widget
zle -N edit-command-line

# -------------------------------
# Zsh Functions
# -------------------------------
# Load custom Functions
for file in "$ZDOTDIR"/functions/*.zsh; do
  source "$file"
done

# Source external plugins (zsh-syntax-highlighting is sourced last below)
source "$ZSHAREDIR/zsh-autosuggestions/zsh-autosuggestions.zsh"

if [[ -n ${_brew_share:-} && -r $_brew_share/zsh-abbr/zsh-abbr.zsh ]]; then
  source "$_brew_share/zsh-abbr/zsh-abbr.zsh"
  if [[ -r $_brew_share/zsh-autosuggestions-abbreviations-strategy/zsh-autosuggestions-abbreviations-strategy.zsh ]]; then
    source "$_brew_share/zsh-autosuggestions-abbreviations-strategy/zsh-autosuggestions-abbreviations-strategy.zsh"
    ZSH_AUTOSUGGEST_STRATEGY=( abbreviations $ZSH_AUTOSUGGEST_STRATEGY )
  fi
fi
unset _brew_share

# -------------------------------
# Zsh Completion Settings
# -------------------------------
zstyle ":completion:*:*:*:*:*" menu select
zstyle ":completion:*" use-cache yes
zstyle ":completion:*" special-dirs true
zstyle ":completion:*" squeeze-slashes true
zstyle ":completion:*" file-sort change
zstyle ":completion:*" matcher-list \
    "m:{[:lower:][:upper:]}={[:upper:][:lower:]}" \
    "r:|=*" \
    "l:|=* r:|=*"

# -------------------------------
# fzf: Fuzzy Finder Configuration
# -------------------------------
if type fzf &>/dev/null; then
  eval "$(fzf --zsh)"
  export FZF_DEFAULT_COMMAND='rg --files'
  export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
fi

# -------------------------------
# direnv: Project Environment Loader
# -------------------------------
if type direnv &>/dev/null; then
  eval "$(direnv hook zsh)"
fi

# -------------------------------
# Starship Prompt
# -------------------------------
if type starship &>/dev/null; then
  export STARSHIP_CONFIG="$(readlink -f "$HOME/.config/starship")/starship.toml"
  eval "$(starship init zsh)"
fi

# -------------------------------
# zoxide: Smart Directory Navigation
# -------------------------------
if type zoxide &>/dev/null; then
  eval "$(zoxide init zsh)"
fi

# -------------------------------
# Atuin: Shell History Manager
# -------------------------------
if type atuin &>/dev/null; then
  eval "$(atuin init zsh)"
fi

# -------------------------------
# rbenv: Ruby Version Manager
# -------------------------------
if type rbenv &>/dev/null; then
  eval "$(rbenv init -)"
fi

# -------------------------------
# npm: Node Package Manager
# -------------------------------
export npm_config_prefix="$HOME/.npm-global"
export PATH="$HOME/.npm-global/bin:$PATH"

# -------------------------------
# Initial Commands
# -------------------------------
if [[ -t 1 ]] && type tabs &>/dev/null; then
  tabs -2 &>/dev/null
fi

source "$ZDOTDIR/initial.zsh"
# -------------------------------

# bun completions
[ -s "$BUN_INSTALL/_bun" ] && source "$BUN_INSTALL/_bun"

# Load syntax highlighting last so it wraps all ZLE widgets cleanly
source "$ZSHAREDIR/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh"
source "$ZDOTDIR/themes/catppuccin_ansi-z-sy-h.zsh"
