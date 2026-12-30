# Mare interactive initialization (~/.config/mare/init.sh)

# Clean zoxide navigation (`z` / `zi`) paired with Mare's async `on = "cd"` middleware.
# Avoids `zoxide init bash`'s per-prompt subshell and `\e[5n]` readline hack.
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
