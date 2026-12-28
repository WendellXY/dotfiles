#!/usr/bin/env sh
set -eu

RIME_DIR="${HOME}/Library/Rime"
CACHE_DIR="${XDG_CACHE_HOME:-${HOME}/.cache}/rime-ice"
RIME_ICE_REPO="https://github.com/iDvel/rime-ice.git"
GRAM_URL="https://github.com/amzxyz/rime-wanxiang-data/releases/download/LTS/wanxiang-lts-zh-hans.gram"
GRAM_PATH="${RIME_DIR}/wanxiang-lts-zh-hans.gram"
SQUIRREL_BIN="/Library/Input Methods/Squirrel.app/Contents/MacOS/Squirrel"

mkdir -p "${RIME_DIR}" "$(dirname "${CACHE_DIR}")"

if [ -d "${CACHE_DIR}/.git" ]; then
  echo "Updating rime-ice..."
  git -C "${CACHE_DIR}" pull --ff-only
else
  echo "Cloning rime-ice..."
  git clone --depth 1 "${RIME_ICE_REPO}" "${CACHE_DIR}"
fi

echo "Syncing rime-ice files into ${RIME_DIR}..."
rsync -a \
  --exclude='.git' \
  --exclude='.github' \
  --exclude='.gitignore' \
  --exclude='*.custom.yaml' \
  --exclude='README*' \
  --exclude='LICENSE*' \
  --exclude='others' \
  "${CACHE_DIR}/" "${RIME_DIR}/"

echo "Downloading Wanxiang LTS grammar model..."
tmp_gram="${GRAM_PATH}.tmp.$$"
trap 'rm -f "${tmp_gram}"' EXIT INT TERM
if [ -f "${GRAM_PATH}" ]; then
  curl -fSL --retry 3 -z "${GRAM_PATH}" -o "${tmp_gram}" "${GRAM_URL}"
  if [ -s "${tmp_gram}" ]; then
    mv "${tmp_gram}" "${GRAM_PATH}"
  else
    rm -f "${tmp_gram}"
    echo "Grammar model is already up to date."
  fi
else
  curl -fSL --retry 3 -o "${tmp_gram}" "${GRAM_URL}"
  mv "${tmp_gram}" "${GRAM_PATH}"
fi
trap - EXIT INT TERM

if [ -x "${SQUIRREL_BIN}" ]; then
  echo "Reloading Squirrel..."
  rm -f "${RIME_DIR}/build/default.yaml" \
        "${RIME_DIR}/build/melt_eng.schema.yaml" \
        "${RIME_DIR}/build/squirrel.yaml" \
        "${RIME_DIR}/build/rime_ice.schema.yaml"
  "${SQUIRREL_BIN}" --reload
  if [ -f "${RIME_DIR}/installation.yaml" ] && grep -q '^sync_dir:' "${RIME_DIR}/installation.yaml"; then
    echo "Syncing Rime user data..."
    "${SQUIRREL_BIN}" --sync
  fi
else
  echo "Squirrel.app not installed yet; run darwin-rebuild switch first, then re-run this script or deploy from Squirrel."
fi
