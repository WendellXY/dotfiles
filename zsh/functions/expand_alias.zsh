# Space and Return write out an alias at the start of a command, so that it can
# be changed and the history has the whole of it. Control-Space types a space
# without that.
_expand_alias_at_start() {
  # Not in the later lines of a loop or a here-document.
  [[ $CONTEXT == start && $LBUFFER != *[[:space:]]* ]] || return
  local whole=${aliases[$LBUFFER]-}
  [[ -n $whole ]] && LBUFFER=$whole
}
expand-alias-space() { _expand_alias_at_start; zle self-insert }
expand-alias-return() { [[ -z $RBUFFER ]] && _expand_alias_at_start; zle accept-line }
zle -N expand-alias-space
zle -N expand-alias-return
bindkey -M viins ' ' expand-alias-space '^M' expand-alias-return '^@' magic-space
bindkey -M isearch ' ' self-insert
