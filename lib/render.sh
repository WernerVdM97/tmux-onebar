# shellcheck shell=bash disable=SC2034,SC2153
# Renders tiles into the square block shape (spec 4.4) and builds the bar options.
#
# A tile becomes one block string per state in a hidden option (@onebar__t_<name>[_<state>];
# @onebar__n_... for the narrow row), because a conditional branch cannot hold the commas of
# #[...] or of a #() in provider text: it is reached through #{E:...}. The groups are lists of
# conditionals that pick a block live. Internal options start with `@onebar__` (two
# underscores), which no tile name can match, so they never read as a tile override.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
. "$(dirname "${BASH_SOURCE[0]}")/palette.sh"
. "$(dirname "${BASH_SOURCE[0]}")/tile.sh"
. "$(dirname "${BASH_SOURCE[0]}")/discover.sh"
. "$(dirname "${BASH_SOURCE[0]}")/clicks.sh"

RD_ARGS=()
RD_SET=""
RD_LIST=""
RD_SKIPPED=""
RD_NOTES=""
RD_GROUP_NAMES=""
RD_ICONS="nerd"
RD_BYTES=0
RD_COLOUR_ERRORS=""

# Queue `set -g NAME VALUE` for one tmux call. A value ending in `;` would read as a
# command separator in argv, so it is escaped.
rd_set() {
  local name="$1" value="$2"
  case $value in *';') value="${value%;}\;" ;; esac
  # tmux refuses one command line of 16 KB or more ("command too long"), so send in pieces
  if [ $((RD_BYTES + ${#value})) -gt 8000 ] && [ ${#RD_ARGS[@]} -gt 0 ]; then
    rd_flush
  fi
  RD_BYTES=$((RD_BYTES + ${#value} + ${#name} + 8))
  [ ${#RD_ARGS[@]} -eq 0 ] || RD_ARGS+=(';')
  RD_ARGS+=(set -g "$name" "$value")
  RD_SET="$RD_SET $name "
}

rd_unset() {
  [ ${#RD_ARGS[@]} -eq 0 ] || RD_ARGS+=(';')
  RD_ARGS+=(set -gu "$1")
}

rd_flush() {
  [ ${#RD_ARGS[@]} -eq 0 ] || ob_tmux "${RD_ARGS[@]}"
  RD_ARGS=()
  RD_BYTES=0
}

# Effective value of KEY in STATE: the state's override, else the base key.
_rd_eff() {
  if [ -n "$2" ] && tile_get "$1.$2"; then return 0; fi
  tile_get "$1"
}

# REPLY = the block for the loaded tile. $1 = wide|narrow, $2 = state (may be empty).
# Wide shows the glyph. Narrow, or @onebar_icons=plain, shows the `plain` word in the icon
# block, or when there is none the text inside the coloured block, like a single pill.
# A `bare` tile draws its own blocks: its text goes out as it is, without padding or background.
rd_block() {
  local variant="$1" st="$2" icon text plain hex on="" out=""
  _rd_eff icon "$st"
  icon="$REPLY"
  _rd_eff text "$st"
  text="$REPLY"
  _rd_eff color "$st"
  pal_resolve "$REPLY"
  hex="$REPLY"
  if tile_get bare && [ "$REPLY" = 1 ]; then
    pal_text "$text" "$hex"
    [ -z "$REPLY" ] || REPLY="$REPLY#[default]"
    return 0
  fi
  tile_get plain
  plain="$REPLY"
  if [ "$variant" = narrow ] || [ "$RD_ICONS" = plain ]; then
    icon="$plain"
    [ -n "$plain" ] || on="$RD_ON"
  fi
  pal_text "$text" "$hex" "$on"
  text="$REPLY"
  if [ -n "$on" ]; then
    icon="$text"
    text=""
  fi
  [ -z "$icon" ] || out="$out#[fg=$RD_ON,bg=$hex] $icon "
  [ -z "$text" ] || out="$out#[fg=$RD_FG,bg=$RD_S1] $text "
  [ -z "$out" ] || out="$out#[default]"
  REPLY="$out"
}

_rd_safe() {
  REPLY="${1//-/_}"
}

# Queues the block options of the loaded tile for one variant (t = wide, n = narrow).
rd_tile_blocks() {
  local name="$1" prefix="$2" variant=wide st
  [ "$prefix" = n ] && variant=narrow
  rd_block "$variant" ""
  [ -n "$REPLY" ] || return 0
  rd_set "@onebar__${prefix}_$name" "$REPLY"
  _rd_safe "$name"
  printf -v "RD_HAS_${REPLY}_$prefix" '%s' 1
  for st in $TL_STATES; do
    rd_block "$variant" "$st"
    rd_set "@onebar__${prefix}_${name}_$st" "$REPLY"
  done
}

# The live picker: a chain of conditionals over the tile's state, ending in the base block.
_rd_pick() {
  local name="$1" prefix="$2" st rev=""
  REPLY="#{E:@onebar__${prefix}_$name}"
  for st in $TL_STATES; do rev="$st $rev"; done
  for st in $rev; do
    REPLY="#{?#{==:#{E:@onebar__s_$name},$st},#{E:@onebar__${prefix}_${name}_$st},$REPLY}"
  done
}

# One group item: the block behind the tile's live conditions, the gap on one side.
# $1 name, $2 prefix (t|n), $3 gap (before|after), $4 the mouse range the group sits in (left|right|none)
rd_item() {
  local name="$1" prefix="$2" gap="$3" body min
  _rd_pick "$name" "$prefix"
  cl_wrap "$name" "$REPLY" "$4"
  if [ "$gap" = before ]; then body=" $REPLY"; else body="$REPLY "; fi
  if tile_get state; then body="#{?#{!=:#{E:@onebar__s_$name},},$body,}"; fi
  if tile_get min_cols; then
    min="$REPLY"
    # `clip` ignores min_cols, so tmux truncates instead
    body="#{?#{||:#{==:#{@onebar_wrap},clip},#{e|>=:#{client_width},$min}},$body,}"
  fi
  if tile_get when; then body="#{?#{E:@onebar__w_$name},$body,}"; fi
  REPLY="#{?#{!=:#{@onebar_$name},off},$body,}"
}

# The formats the items call back into: a tile's state and when.
rd_tile_formats() {
  local name="$1"
  if tile_get state; then rd_set "@onebar__s_$name" "$REPLY"; fi
  if tile_get when; then rd_set "@onebar__w_$name" "$REPLY"; fi
}

rd_use_tile() {
  local ref
  _rd_safe "$1"
  ref="RD_R_$REPLY"
  TL_REC="${!ref}"
  ref="RD_S_$REPLY"
  TL_STATES="${!ref}"
}

# Parses every discovered tile. Valid ones are kept (RD_LIST: "side rank name" lines),
# the rest are listed in RD_SKIPPED as "\nname<TAB>source<TAB>reason"; RD_NOTES holds
# warnings about tiles that did load, in the same shape.
rd_load_tiles() {
  local name source path side
  RD_SKIPPED=""
  RD_NOTES=""
  RD_LIST=""
  CL_NAMES=""
  ob_discover
  while IFS=$'\t' read -r name source path; do
    [ -n "$name" ] || continue
    if ! tile_parse "$path"; then
      RD_SKIPPED="$RD_SKIPPED"$'\n'"$name"$'\t'"$source"$'\t'"$TL_ERROR"
      continue
    fi
    if tile_get requires && ! command -v "$REPLY" >/dev/null 2>&1; then
      RD_SKIPPED="$RD_SKIPPED"$'\n'"$name"$'\t'"$source"$'\t'"requires: $REPLY is not on PATH"
      continue
    fi
    [ -z "$TL_UNKNOWN" ] || RD_NOTES="$RD_NOTES"$'\n'"$name"$'\t'"$source"$'\t'"unknown keys ignored: $TL_UNKNOWN"
    if tile_get click && [ -n "$REPLY" ] && ! cl_add "$name" "$REPLY"; then
      RD_NOTES="$RD_NOTES"$'\n'"$name"$'\t'"$source"$'\t'"click ignored: $REPLY"
    fi
    _rd_safe "$name"
    printf -v "RD_R_$REPLY" '%s' "$TL_REC"
    printf -v "RD_S_$REPLY" '%s' "$TL_STATES"
    tile_get side
    side="$REPLY"
    tile_get rank
    RD_LIST="$RD_LIST$side $REPLY $name"$'\n'
  done <<EOF2
${OB_TILES#$'\n'}
EOF2
}

# Tile names on one or more sides ("right|top-right") in bar order. asc: low rank first (the
# right group, whose outer edge is the right); desc: high rank first (left and top, whose outer
# edge is the left).
rd_side_names() {
  local side="$1" dir="$2" order="-k2,2n"
  [ "$dir" = desc ] && order="-k2,2nr"
  printf '%s' "$RD_LIST" | grep -E "^($side) " | LC_ALL=C sort $order -k3,3 | cut -d' ' -f3
}

# $1 side (or "a|b"), $2 asc|desc, $3 prefix (t|n), $4 gap, $5 mouse range. REPLY = the group format.
rd_group() {
  local side="$1" dir="$2" prefix="$3" gap="$4" range="$5" name out="" ref
  RD_GROUP_NAMES=""
  for name in $(rd_side_names "$side" "$dir"); do
    _rd_safe "$name"
    ref="RD_HAS_${REPLY}_$prefix"
    [ -n "${!ref}" ] || continue
    rd_use_tile "$name"
    rd_item "$name" "$prefix" "$gap" "$range"
    out="$out$REPLY"
    RD_GROUP_NAMES="$RD_GROUP_NAMES${RD_GROUP_NAMES:+ }$name"
  done
  REPLY="$out"
}

# REPLY = the colour of option $1 (a role, a hue or #rrggbb), else the role $2. A value that is
# none of those falls back to $2 and is listed in RD_COLOUR_ERRORS for `onebar doctor`.
rd_colour() {
  local opt="$1" default="$2" v
  v="$(ob_opt "$opt")"
  if [ -n "$v" ]; then
    if [[ $v =~ ^#[0-9A-Fa-f]{6}$ ]]; then
      REPLY="$v"
      return 0
    fi
    if pal_resolve "$v"; then return 0; fi
    RD_COLOUR_ERRORS="$RD_COLOUR_ERRORS$opt: '$v' is not a hue, a role or #rrggbb"$'\n'
  fi
  pal_resolve "$default"
}

# Sets RD_BG (the strip), RD_S1 (text blocks) and RD_TAB (inactive tab bodies) from the options
# or the defaults.
rd_surfaces() {
  RD_COLOUR_ERRORS=""
  rd_colour @onebar_strip_bg bg_sunk
  RD_BG="$REPLY"
  rd_colour @onebar_text_bg surface_1
  RD_S1="$REPLY"
  # an inactive tab's body follows the text blocks unless @onebar_tab_bg says otherwise
  RD_TAB="$RD_S1"
  if [ -n "$(ob_opt @onebar_tab_bg)" ]; then
    rd_colour @onebar_tab_bg surface_1
    RD_TAB="$REPLY"
  fi
}
