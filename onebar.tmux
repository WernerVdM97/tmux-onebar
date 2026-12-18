#!/usr/bin/env bash
# tmux-onebar entry point (TPM loads it; otherwise `run-shell` this file from tmux.conf).
# Marks onebar as loaded, then builds the bar. Safe to run again.

main() {
  command -v tmux >/dev/null 2>&1 || exit 0
  local dir version
  dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  version="$(cat "$dir/VERSION")"
  . "$dir/lib/common.sh"
  ob_tmux_version
  if [ -n "$REPLY" ] && ! ob_version_ge "$REPLY" "$OB_MIN_TMUX"; then
    printf 'tmux-onebar needs tmux %s or newer (this is %s); not loaded.\n' "$OB_MIN_TMUX" "$REPLY"
    exit 0
  fi
  tmux set -g @onebar_version "$version"
  # Hooks only re-pick the row count; they never re-query the tiles. A fixed slot means a
  # reload replaces the hook instead of stacking copies.
  local hook
  for hook in client-resized client-attached client-detached client-session-changed; do
    tmux set-hook -g "${hook}[10]" "run-shell -b \"'$dir/bin/onebar' rows >/dev/null 2>&1; true\""
  done
  # clicking the session block opens the session picker
  tmux bind-key -T root MouseDown1StatusLeft choose-tree -Zs
  "$dir/bin/onebar" rebuild
}

main "$@"
