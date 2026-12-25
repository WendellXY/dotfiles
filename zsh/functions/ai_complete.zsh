# Local mesh AI command completion widget (Alt-E or Ctrl-X Ctrl-A).
# Sends the current buffer + lightweight local context (OS, cwd, directory
# entries, recent Atuin history for this cwd) to the private EasyTier
# llama-server on tzeentch and replaces the buffer in place for review.

_zsh_ai_complete() {
  emulate -L zsh
  setopt pipefail

  local query="$BUFFER"
  [[ -z "${query//[[:space:]]/}" ]] && return 0

  if ! (( $+commands[curl] )) || ! (( $+commands[jq] )); then
    zle -M "AI complete requires curl and jq"
    return 1
  fi

  local endpoint="${ZSH_AI_ENDPOINT:-http://10.144.144.6:11435}"
  local os_name os_desc cwd entries recent_cmds user_prompt payload response cmd
  os_name="$(uname -s)"
  if [[ "$os_name" == "Darwin" ]]; then
    os_desc="macOS (BSD find/sed/stat, not GNU)"
  else
    os_desc="$os_name"
  fi
  cwd="$PWD"
  entries="$(ls -1A 2>/dev/null | head -n 15 | paste -sd ', ' -)"
  if (( $+commands[atuin] )); then
    recent_cmds="$(atuin search --cwd "$cwd" --limit 5 --cmd-only 2>/dev/null || true)"
  fi

  local sys_prompt="You are a concise shell command generator. Output ONLY a single executable zsh command for ${os_desc}. No markdown code fences, no backticks, no commentary or explanation."
  user_prompt="cwd: ${cwd}"
  [[ -n "$entries" ]] && user_prompt+=$'\n'"files: ${entries}"
  [[ -n "$recent_cmds" ]] && user_prompt+=$'\n'"recent commands in cwd:"$'\n'"${recent_cmds}"
  user_prompt+=$'\n'"request or partial command: ${query}"

  payload="$(jq -n \
    --arg sys "$sys_prompt" \
    --arg usr "$user_prompt" \
    '{
      messages: [
        {role: "system", content: $sys},
        {role: "user", content: $usr}
      ],
      temperature: 0.1,
      max_tokens: 256,
      stream: false,
      chat_template_kwargs: {enable_thinking: false}
    }')"

  local -a curl_args=(
    -fsS
    --connect-timeout 2
    --max-time 15
    -H "Content-Type: application/json"
  )
  local api_key="${ZSH_AI_API_KEY:-}"
  if [[ -z "$api_key" && -r "${HOME}/.config/llama-server/api-key" ]]; then
    api_key="$(<"${HOME}/.config/llama-server/api-key")"
  fi
  if [[ -n "$api_key" ]]; then
    curl_args+=(-H "Authorization: Bearer ${api_key}")
  fi

  zle -M "AI completing via ${endpoint}..."
  zle -R

  if ! response="$(curl "${curl_args[@]}" "${endpoint%/}/v1/chat/completions" -d "$payload" 2>/dev/null)"; then
    zle -M "AI complete failed (cannot reach ${endpoint})"
    return 1
  fi

  cmd="$(printf '%s' "$response" | jq -r '.choices[0].message.content // empty' 2>/dev/null)"
  # Strip accidental markdown fences and surrounding blank lines
  cmd="$(printf '%s\n' "$cmd" | sed -e '/^```/d' | awk 'NF {p=1} p' | sed -e 's/[[:space:]]*$//')"

  if [[ -z "$cmd" ]]; then
    zle -M "AI complete returned empty response"
    return 1
  fi

  BUFFER="$cmd"
  CURSOR=${#BUFFER}
  zle -M ""
  zle -R
}

zle -N _zsh_ai_complete
bindkey -M viins '^[e' _zsh_ai_complete
bindkey -M vicmd '^[e' _zsh_ai_complete
bindkey -M viins '^X^A' _zsh_ai_complete
bindkey -M vicmd '^X^A' _zsh_ai_complete
