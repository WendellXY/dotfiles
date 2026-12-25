# System summary. In Lunae only in the first terminal of a session: it takes
# about 90 ms, which every split and tab would wait for.
() {
  emulate -L zsh
  [[ -o interactive ]] && (( $+commands[fastfetch] )) || return 0
  if [[ -n ${LUNAE_SESSION:-} ]] && (( $+commands[jq] )); then
    local lunae=${LUNAE_BIN:-lunae} count
    count=$("$lunae" ls --json 2>/dev/null | jq -r --arg me "$LUNAE_SESSION" \
      '(.[] | select(.id == $me).group.id) as $own | map(select(.group.id == $own)) | length' 2>/dev/null)
    [[ -n $count && $count != 1 ]] && return 0
  fi
  fastfetch
}
