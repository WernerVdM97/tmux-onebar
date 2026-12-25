# shellcheck shell=bash disable=SC2034
# Tile files (spec 4.2): one `KEY=value` file per tile, parsed and never sourced.
#
#   ob_option_names          list the @onebar_* options once, for the overrides below
#   tile_parse FILE          parse one tile; returns 1 and sets TL_ERROR when it must be skipped
#   tile_get KEY             REPLY = the tile's value for KEY (1 when the key is unset)
#
# After tile_parse: TL_NAME, TL_STATES (words with state overrides), TL_UNKNOWN (ignored keys),
# TL_ERROR (reasons, "; " separated). The tile itself is TL_REC: one "\nkey=value" segment per
# key, because bash 3.2 has no associative arrays.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
. "$(dirname "${BASH_SOURCE[0]}")/palette.sh"

TL_BASE_KEYS="rank side icon color text plain bare when requires min_cols state job every click"
# Keys that take a `.state` suffix, written `_state` in an @onebar_<name>_<key> override.
TL_STATE_KEYS="icon color text"

OB_OPT_NAMES=""

ob_option_names() {
  OB_OPT_NAMES="$(ob_tmux show -g 2>/dev/null | sed -n 's/^\(@onebar_[^ ]*\) .*/\1/p')"
}

TL_REC=""
TL_NAME=""
TL_STATES=""
TL_UNKNOWN=""
TL_ERROR=""
TL_OVERRIDDEN=""

_tl_get() {
  local rest
  case "$TL_REC" in
    *$'\n'"$1="*)
      rest="${TL_REC#*$'\n'"$1="}"
      REPLY="${rest%%$'\n'*}"
      return 0
      ;;
  esac
  REPLY=""
  return 1
}

tile_get() {
  _tl_get "$@"
}

_tl_set() {
  local k="$1" v="$2" pre rest post=""
  case "$TL_REC" in
    *$'\n'"$k="*)
      pre="${TL_REC%%$'\n'"$k="*}"
      rest="${TL_REC#*$'\n'"$k="}"
      case $rest in *$'\n'*) post=$'\n'"${rest#*$'\n'}" ;; esac
      TL_REC="$pre$post"
      ;;
  esac
  TL_REC="$TL_REC"$'\n'"$k=$v"
  case $k in
    *.*)
      case " $TL_STATES " in *" ${k#*.} "*) ;; *) TL_STATES="$TL_STATES${TL_STATES:+ }${k#*.}" ;; esac
      ;;
  esac
}

_tl_err() {
  TL_ERROR="$TL_ERROR${TL_ERROR:+; }$1"
}

# \xNN escapes to bytes; any other backslash stays as written.
tile_decode() {
  local rest="$1" out="" c
  while :; do
    case $rest in
      *'\x'*) ;;
      *) break ;;
    esac
    out="$out${rest%%\\x*}"
    rest="${rest#*\\x}"
    if [[ $rest =~ ^([0-9A-Fa-f]{2}) ]]; then
      # shellcheck disable=SC2059  # the \x escape is the point
      printf -v c "\\x${BASH_REMATCH[1]}"
      out="$out$c"
      rest="${rest:2}"
    else
      out="$out\\x"
    fi
  done
  REPLY="$out$rest"
}

_tl_trim() {
  REPLY="$1"
  REPLY="${REPLY#"${REPLY%%[![:space:]]*}"}"
  REPLY="${REPLY%"${REPLY##*[![:space:]]}"}"
}

_tl_known_key() {
  local k="$1" base suffix
  case " $TL_BASE_KEYS tile " in *" $k "*) return 0 ;; esac
  case $k in
    *.*)
      base="${k%%.*}"
      suffix="${k#*.}"
      case " $TL_STATE_KEYS " in *" $base "*) ;; *) return 1 ;; esac
      [[ $suffix =~ ^[a-z0-9_]+$ ]] || return 1
      return 0
      ;;
  esac
  return 1
}

# An override option name's key part to a tile key, or fail.
_tl_option_key() {
  local rest="$1" base
  case " $TL_BASE_KEYS " in *" $rest "*) REPLY="$rest"; return 0 ;; esac
  for base in $TL_STATE_KEYS; do
    case $rest in
      "${base}_"?*)
        REPLY="$base.${rest#"${base}_"}"
        [[ ${REPLY#*.} =~ ^[a-z0-9_]+$ ]] && return 0
        ;;
    esac
  done
  return 1
}

_tl_apply_overrides() {
  local opt rest val
  TL_OVERRIDDEN=""
  for opt in $OB_OPT_NAMES; do
    case $opt in
      "@onebar_${TL_NAME}_"?*)
        _tl_option_key "${opt#"@onebar_${TL_NAME}_"}" || continue
        rest="$REPLY"
        val="$(ob_opt "$opt")"
        [ -n "$val" ] || continue
        _tl_set "$rest" "$val"
        TL_OVERRIDDEN="$TL_OVERRIDDEN $rest=$opt"
        ;;
    esac
  done
}

_tl_from() {
  case "$TL_OVERRIDDEN" in
    *" $1="*)
      REPLY="${TL_OVERRIDDEN#*" $1="}"
      REPLY=" (from ${REPLY%% *})"
      ;;
    *) REPLY="" ;;
  esac
}

_tl_check_colour() {
  local key="$1" val="$2"
  pal_resolve "$val" && return 0
  _tl_from "$key"
  _tl_err "$key: unknown colour '$val'$REPLY"
}

_tl_check_text() {
  local key="$1" name
  pal_text "$2" "" && return 0
  name="$REPLY"
  _tl_from "$key"
  _tl_err "$key: unknown colour '@$name'$REPLY"
}

_tl_check_int() {
  local key="$1" val="$2" minimum="$3"
  if [[ $val =~ ^-?[0-9]+$ ]] && { [ "$minimum" = any ] || [ "$val" -ge "$minimum" ]; }; then
    return 0
  fi
  _tl_from "$key"
  _tl_err "$key: '$val' is not $([ "$minimum" = any ] && echo 'an integer' || echo 'a positive integer')$REPLY"
}

_tl_validate() {
  local key val st
  _tl_get tile
  case $REPLY in
    "") _tl_err "tile: missing, a tile file needs tile=1" ;;
    1) ;;
    *) _tl_err "tile: unsupported contract version '$REPLY'" ;;
  esac
  [[ $TL_NAME =~ ^[a-z0-9-]+$ ]] || _tl_err "name: '$TL_NAME' does not match [a-z0-9-]+"
  if _tl_get side; then
    case $REPLY in
      left | right | top | top-right) ;;
      *)
        val="$REPLY"
        _tl_from side
        _tl_err "side: '$val' is not left, right, top or top-right$REPLY"
        ;;
    esac
  fi
  if _tl_get rank; then _tl_check_int rank "$REPLY" any; fi
  if _tl_get min_cols; then _tl_check_int min_cols "$REPLY" 1; fi
  if _tl_get every; then _tl_check_int every "$REPLY" 1; fi
  if _tl_get job && ! _tl_get every; then _tl_err "job: needs every"; fi
  if _tl_get color; then _tl_check_colour color "$REPLY"; fi
  if _tl_get text; then _tl_check_text text "$REPLY"; fi
  for st in $TL_STATES; do
    if _tl_get "color.$st"; then _tl_check_colour "color.$st" "$REPLY"; fi
    if _tl_get "text.$st"; then _tl_check_text "text.$st" "$REPLY"; fi
  done
  [ -z "$TL_ERROR" ]
}

# Regular expressions cost about 2 ms a match in a UTF-8 locale on macOS, so the parse runs in
# the C locale (tile text is bytes to it, which is all it needs).
tile_parse() {
  local had=${LC_ALL+x} old=${LC_ALL-} rc
  LC_ALL=C
  _tile_parse "$@"
  rc=$?
  LC_ALL=$old
  [ -n "$had" ] || unset LC_ALL
  return $rc
}

_tile_parse() {
  local file="$1" line key val base
  local rx='^[[:space:]]*([a-z][a-z0-9_]*(\.[a-z0-9_]+)?)[[:space:]]*=(.*)$'
  TL_REC=""
  TL_STATES=""
  TL_UNKNOWN=""
  TL_ERROR=""
  base="${file##*/}"
  TL_NAME="${base%.tile}"
  if [ ! -r "$file" ] || [ -d "$file" ]; then
    _tl_err "cannot read $file"
    return 1
  fi
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    [[ $line =~ ^[[:space:]]*(#|$) ]] && continue
    if [[ $line =~ $rx ]]; then
      key="${BASH_REMATCH[1]}"
      _tl_trim "${BASH_REMATCH[3]}"
      val="$REPLY"
      if _tl_known_key "$key"; then
        _tl_set "$key" "$val"
      else
        TL_UNKNOWN="$TL_UNKNOWN${TL_UNKNOWN:+ }$key"
      fi
    fi
  done <"$file"
  _tl_apply_overrides
  # decode the glyph keys once all sources are merged
  for key in icon plain $(for val in $TL_STATES; do printf 'icon.%s ' "$val"; done); do
    if _tl_get "$key"; then
      tile_decode "$REPLY"
      _tl_set "$key" "$REPLY"
    fi
  done
  _tl_defaults
  _tl_validate
}

# Absent keys the renderer relies on.
_tl_defaults() {
  _tl_get side || _tl_set side right
  _tl_get rank || _tl_set rank 0
  _tl_get color || _tl_set color accent
}
