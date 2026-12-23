# shellcheck shell=bash
# onebar list and onebar doctor: read-only reports. They never write options.
. "$ONEBAR_ROOT/lib/common.sh"
. "$ONEBAR_ROOT/lib/render.sh"
. "$ONEBAR_ROOT/lib/jobs.sh"

# Reads the tiles the way a rebuild does, but from the registry cache when there is one.
_cm_load() {
  export ONEBAR_USE_CACHE=1
  pal_load
  ob_option_names
  rd_load_tiles
}

# $1 = tile name; the reason it was skipped, empty when it loaded.
_cm_skip_reason() {
  local line name source reason
  while IFS=$'\t' read -r name source reason; do
    [ "$name" = "$1" ] || continue
    printf '%s' "$reason"
    return 0
  done <<EOF2
${RD_SKIPPED#$'\n'}
EOF2
}

ob_list() {
  local name source path state reason tog
  _cm_load
  printf '%-16s %-10s %s\n' name source enabled
  while IFS=$'\t' read -r name source path; do
    [ -n "$name" ] || continue
    reason="$(_cm_skip_reason "$name")"
    tog="$(ob_opt "@onebar_$name")"
    if [ -n "$reason" ]; then
      state=skipped
    elif [ "$tog" = off ]; then
      state=off
    else
      state=on
    fi
    printf '%-16s %-10s %s\n' "$name" "$source" "$state"
  done <<EOF2
$(printf '%s' "${OB_TILES#$'\n'}" | LC_ALL=C sort -t"$(printf '\t')" -k1,1)
EOF2
}

# Doctor's verdict colours from the palette roles, set only when stdout is a terminal and
# NO_COLOR is unset or empty: CM_OK, CM_WARN, CM_BAD, CM_MUTE and CM_OFF.
_cm_colours() {
  local role var hex
  CM_OK="" CM_WARN="" CM_BAD="" CM_MUTE="" CM_OFF=""
  [ -t 1 ] && [ -z "${NO_COLOR:-}" ] || return 0
  for role in ok:CM_OK warn:CM_WARN error:CM_BAD muted:CM_MUTE; do
    var="${role#*:}"
    pal_resolve "${role%%:*}" || continue
    hex="${REPLY#\#}"
    printf -v "$var" '\033[38;2;%d;%d;%dm' "$((16#${hex:0:2}))" "$((16#${hex:2:2}))" "$((16#${hex:4:2}))"
  done
  printf -v CM_OFF '\033[0m'
}

# $1 = escape (may be empty), $2 = word, $3 = column width. Padded on the plain word, so the
# escapes never shift the column after it.
_cm_tag() {
  local pad=$(($3 - ${#2}))
  [ "$pad" -gt 0 ] || pad=0
  if [ -n "$1" ]; then
    printf '%s%s%s%*s' "$1" "$2" "$CM_OFF" "$pad" ''
  else
    printf '%s%*s' "$2" "$pad" ''
  fi
}

# REPLY = path $1 as one shell word, with ~ for the home folder.
_cm_path() {
  case $1 in
    "$HOME"/*) printf -v REPLY '%s/%q' '~' "${1#"$HOME"/}" ;;
    *) printf -v REPLY '%q' "$1" ;;
  esac
}

# The mouse is off: a line for the user to paste that turns it on. It only gets printed. The config
# line goes at the end of the last file tmux loaded that the user can write, where nothing in the
# files overrides it, or into the file tmux looks for when it loaded none.
_cm_mouse() {
  local file target="$HOME/.tmux.conf" found line="" at="" add="echo 'set -g mouse on'"
  local rx='^[[:space:]]*set(-option)?[[:space:]]+(-[^[:space:]]+[[:space:]]+)*mouse[[:space:]]+["'\'']?(on|yes|1|off|no|0)'
  while IFS= read -r file; do
    [ -f "$file" ] || continue
    found="$(grep -nE "$rx" "$file" 2>/dev/null | tail -n 1)"
    [ -z "$found" ] || { line="$found"; at="$file"; }
    [ ! -w "$file" ] || target="$file"
  done <<EOF2
$(ob_tmux -u display -p '#{config_files}' 2>/dev/null | tr ',' '\n')
EOF2
  printf '  the mouse is off, so tmux sees no clicks. '
  if [ -n "$line" ]; then
    _cm_path "$at"
    if [[ ${line#*:} =~ $rx ]] && [[ ${BASH_REMATCH[3]} =~ ^(off|no|0)$ ]]; then
      printf '%s turns it off in line %s. Change that line to on, then run:\n' "$REPLY" "${line%%:*}"
    else
      printf '%s turns it on in line %s, so only this server needs it:\n' "$REPLY" "${line%%:*}"
    fi
    printf '  tmux set -g mouse on\n'
    return 0
  fi
  # a last line that is not ended would swallow the new one
  [ -z "$(tail -c 1 "$target" 2>/dev/null)" ] || add="printf '\\nset -g mouse on\\n'"
  _cm_path "$target"
  printf 'To turn it on, now and for good:\n  %s >> %s && tmux set -g mouse on\n' "$add" "$REPLY"
}

# The clicks line. Whoever turned clicks off or bound the key meant to, so it is never a problem.
_cm_clicks() {
  cl_state
  case $CL_STATE in
    none)
      _cm_tag "$CM_OK" clicks 10
      printf 'no clickable tiles\n'
      return 0
      ;;
    off)
      _cm_tag "$CM_MUTE" clicks 10
      printf 'off (@onebar_click)\n'
      return 0
      ;;
    old)
      _cm_tag "$CM_WARN" clicks 10
      if [ -n "$CL_VERSION" ]; then
        printf 'need tmux %s or newer (the server is %s): %s\n' "$CL_MIN_TMUX" "$CL_VERSION" "$CL_NAMES"
      else
        printf 'no tmux server to check them on: %s\n' "$CL_NAMES"
      fi
      return 0
      ;;
    user)
      _cm_tag "$CM_WARN" clicks 10
      printf 'off, MouseDown1Status has a binding of your own. To click %s too, bind it like this and rebuild:\n' "$CL_NAMES"
      cl_line
      printf '  %s\n' "$REPLY"
      ;;
    on)
      _cm_tag "$([ "$(ob_opt mouse)" = on ] && printf %s "$CM_OK" || printf %s "$CM_WARN")" clicks 10
      printf '%s\n' "$CL_NAMES"
      [ "$CL_OWNER" != default ] || printf '  MouseDown1Status is still tmux'\''s own: run onebar rebuild\n'
      ;;
  esac
  [ "$(ob_opt mouse)" = on ] || _cm_mouse
}

ob_doctor() {
  local problems=0 name source reason line count skipped=0 tone
  _cm_load
  _cm_colours
  ob_tmux_version
  if [ -z "$REPLY" ]; then
    _cm_tag "$CM_BAD" tmux 10
    printf 'not found\n'
    problems=1
  elif ob_version_ge "$REPLY" "$OB_MIN_TMUX"; then
    _cm_tag "$CM_OK" tmux 10
    printf '%s (minimum %s)\n' "$REPLY" "$OB_MIN_TMUX"
  else
    _cm_tag "$CM_BAD" tmux 10
    printf '%s is older than the minimum %s\n' "$REPLY" "$OB_MIN_TMUX"
    problems=1
  fi
  if [ -n "$PAL_ERROR" ]; then
    _cm_tag "$CM_BAD" palette 10
    printf 'built-in (%s)\n' "$PAL_ERROR"
    problems=1
  else
    tone="$CM_OK"
    [ -z "$PAL_UNKNOWN" ] || tone="$CM_WARN"
    _cm_tag "$tone" palette 10
    printf '%s\n' "$PAL_SOURCE"
  fi
  [ -z "$PAL_UNKNOWN" ] || printf '          unknown keys ignored: %s\n' "$PAL_UNKNOWN"
  rd_surfaces
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    _cm_tag "$CM_BAD" option 10
    printf '%s\n' "$line"
    problems=1
  done <<EOF3
$RD_COLOUR_ERRORS
EOF3

  while IFS=$'\t' read -r name source reason; do
    [ -n "$name" ] || continue
    skipped=$((skipped + 1))
  done <<EOF2
${RD_SKIPPED#$'\n'}
EOF2
  count="$(printf '%s' "$RD_LIST" | grep -c . || true)"
  if [ "$skipped" -gt 0 ]; then
    tone="$CM_BAD"
  elif [ -n "${RD_NOTES#$'\n'}" ]; then
    tone="$CM_WARN"
  else
    tone="$CM_OK"
  fi
  _cm_tag "$tone" tiles 10
  printf '%s loaded, %s skipped\n' "$count" "$skipped"
  while IFS=$'\t' read -r name source reason; do
    [ -n "$name" ] || continue
    printf '  '
    _cm_tag "$CM_BAD" skipped 8
    printf '%s (%s): %s\n' "$name" "$source" "$reason"
    problems=1
  done <<EOF2
${RD_SKIPPED#$'\n'}
EOF2
  while IFS=$'\t' read -r name source reason; do
    [ -n "$name" ] || continue
    printf '  '
    _cm_tag "$CM_WARN" note 8
    printf '%s (%s): %s\n' "$name" "$source" "$reason"
  done <<EOF2
${RD_NOTES#$'\n'}
EOF2
  while IFS=$'\t' read -r name reason; do
    [ -n "$name" ] || continue
    printf '  '
    _cm_tag "$CM_MUTE" absent 8
    printf '%s (registry): %s\n' "$name" "$reason"
  done <<EOF2
${OB_DISC_SKIPS#$'\n'}
EOF2

  _cm_clicks

  # kept jobs are working as meant, so foreign is never a problem
  jb_foreign "$(ob_opt status-right)"
  _cm_tag "$CM_OK" foreign 10
  if [ -n "$REPLY" ]; then
    printf 'jobs kept in status-right:\n'
    while IFS= read -r line; do
      [ -z "$line" ] || printf '  %s\n' "$line"
    done <<EOF2
$REPLY
EOF2
  else
    printf 'no other jobs in status-right\n'
  fi
  [ "$problems" -eq 0 ]
}
