#!/usr/bin/env bash
# Download Piper TTS voices into ./voices (mounted read-only at /data/voices).
#
# Usage:
#   ./scripts/fetch-voices.sh                          # the default set below
#   ./scripts/fetch-voices.sh fr_FR-siwis-low          # add a language
#   ./scripts/fetch-voices.sh nl_BE-nathalie-medium    # try another Dutch voice
#
# No account, token or huggingface-cli needed — the repo is public. Adding a
# language is just dropping the .onnx/.onnx.json pair here; the backend scans
# the folder on startup and needs no code change (see services/tts.py).
#
# Browse the catalogue at https://huggingface.co/rhasspy/piper-voices
# Voice ids look like <lang>_<REGION>-<name>-<quality>, quality being one of
# x_low / low / medium / high. Prefer `low`: ~20 MB and comfortably faster than
# realtime on a modest CPU.
#
# Idempotent: already-downloaded files are skipped.
set -euo pipefail

BASE_URL="https://huggingface.co/rhasspy/piper-voices/resolve/main"
DEST="${DEST:-$(cd "$(dirname "$0")/.." && pwd)/voices}"

DEFAULT_VOICES=(
  nl_NL-mls_7432-low
  nl_BE-nathalie-x_low
  en_US-lessac-low
  en_GB-alan-low
  de_DE-thorsten-low
  # Two medium voices per language for Dutch and English — bigger and slower
  # than the low ones above, but noticeably less tinny. Kept to two flavours
  # each so the dialog stays short and the download stays reasonable.
  nl_NL-mls-medium
  nl_BE-nathalie-medium
  en_US-lessac-medium
  en_GB-alan-medium
)

VOICES=("$@")
if [ ${#VOICES[@]} -eq 0 ]; then
  VOICES=("${DEFAULT_VOICES[@]}")
fi

mkdir -p "$DEST"
echo "→ Destination: $DEST"

for voice in "${VOICES[@]}"; do
  # nl_NL-mls_7432-low → locale=nl_NL, name=mls_7432, quality=low
  IFS='-' read -r locale name quality <<<"$voice"
  if [ -z "${locale:-}" ] || [ -z "${name:-}" ] || [ -z "${quality:-}" ]; then
    echo "✗ Skipping '$voice': expected <lang>_<REGION>-<name>-<quality>." >&2
    continue
  fi
  family="${locale%%_*}"
  remote="$BASE_URL/$family/$locale/$name/$quality"

  for suffix in onnx onnx.json; do
    target="$DEST/$voice.$suffix"
    if [ -s "$target" ]; then
      echo "  = $voice.$suffix (already present)"
      continue
    fi
    echo "  ↓ $voice.$suffix"
    # Download to a temp name so an interrupted run can't leave a half file
    # that the backend would then try to load.
    if ! curl -fsSL "$remote/$voice.$suffix" -o "$target.part"; then
      rm -f "$target.part"
      echo "✗ Failed to download $voice.$suffix — check the voice id." >&2
      continue 2
    fi
    mv "$target.part" "$target"
  done
done

echo
echo "→ Installed voices:"
ls -1 "$DEST"/*.onnx 2>/dev/null | xargs -n1 basename 2>/dev/null || echo "  (none)"
echo
echo "Restart the backend to pick up new voices."
echo "Voice licences: see the MODEL_CARD next to each voice in the HuggingFace repo."
