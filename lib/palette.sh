# shellcheck shell=bash disable=SC2034
# Hue and role names to hex (spec 2.3). Built-in Catppuccin Mocha, then an optional palette
# file on top. bash 3.2: no associative arrays, so values live in OB_C_<catppuccin name> and
# OB_D_<hue or role name> variables.
#
#   pal_load [file]     build the table (file, else $ONEBAR_PALETTE, else @onebar_palette,
#                       else the current huemax theme)
#   pal_resolve NAME    sets REPLY to #rrggbb; returns 1 for a name that is not a hue or role
#
# Theme-specific names (mauve, nord8) are input only: pal_resolve refuses them, so a tile
# can never depend on one.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

PAL_HUES="red coral orange amber yellow lime green teal cyan sky blue indigo purple magenta pink rose"
PAL_ROLES="bg_sunk bg surface_1 surface_2 surface_3 border fg fg_dim fg_mute fg_faint on_accent accent ok warn error info muted"
PAL_CATPPUCCIN="rosewater flamingo pink mauve red maroon peach yellow green teal sky sapphire blue lavender text subtext1 subtext0 overlay2 overlay1 overlay0 surface2 surface1 surface0 base mantle crust bar"
# Names only Catppuccin uses: any of them in a file says its `sky` is Catppuccin's sky, not
# our sky hue (which is Catppuccin's sapphire).
PAL_CATPPUCCIN_ONLY="rosewater flamingo mauve maroon peach sapphire lavender text subtext1 subtext0 overlay2 overlay1 overlay0 surface2 surface1 surface0 base mantle crust bar"

PAL_BUILTIN="rosewater:#f5e0dc flamingo:#f2cdcd pink:#f5c2e7 mauve:#cba6f7 red:#f38ba8 maroon:#eba0ac peach:#fab387 yellow:#f9e2af green:#a6e3a1 teal:#94e2d5 sky:#89dceb sapphire:#74c7ec blue:#89b4fa lavender:#b4befe text:#cdd6f4 subtext1:#bac2de subtext0:#a6adc8 overlay2:#9399b2 overlay1:#7f849c overlay0:#6c7086 surface2:#585b70 surface1:#45475a surface0:#313244 base:#1e1e2e mantle:#181825 crust:#11111b"

# Catppuccin has no amber, lime or magenta; fixed values (OKLCH midpoints of their
# neighbours) until the theme phase derives them.
PAL_AMBER="#facb97"
PAL_LIME="#d8e29d"
PAL_MAGENTA="#e4b3ee"

PAL_SOURCE=""
PAL_MODE="dark"
PAL_UNKNOWN=""
PAL_ERROR=""
PAL_LOADED=""

_pal_has() {
  case " $1 " in *" $2 "*) return 0 ;; esac
  return 1
}

_pal_clear() {
  local n v
  for n in $PAL_CATPPUCCIN; do
    v="OB_C_$n"
    unset "$v"
  done
  for n in $PAL_HUES $PAL_ROLES; do
    v="OB_D_$n"
    unset "$v"
  done
  PAL_SOURCE="built-in"
  PAL_MODE="dark"
  PAL_UNKNOWN=""
  PAL_ERROR=""
  PAL_LOADED=1
}

# Reads `name=#rrggbb` and `name = "#rrggbb"` lines into $PAL_PAIRS (newline separated).
# Anything else is skipped: comments, blank lines, values that are not six hex digits.
_pal_read() {
  # Regular expressions cost about 2 ms a match in a UTF-8 locale on macOS; the file is ASCII,
  # so parse it in the C locale.
  local had=${LC_ALL+x} old=${LC_ALL-} line key val rx='^[[:space:]]*([A-Za-z][A-Za-z0-9_]*)[[:space:]]*=[[:space:]]*["'"'"']?(#[0-9A-Fa-f]{6})["'"'"']?[[:space:]]*(#.*)?$'
  local moderx='^[[:space:]]*mode[[:space:]]*=[[:space:]]*["'"'"']?(dark|light)["'"'"']?[[:space:]]*$'
  PAL_PAIRS=""
  LC_ALL=C
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    if [[ $line =~ $moderx ]]; then
      PAL_MODE="${BASH_REMATCH[1]}"
    elif [[ $line =~ $rx ]]; then
      key="${BASH_REMATCH[1]}"
      val="${BASH_REMATCH[2]}"
      case $val in *[A-F]*) val="$(printf '%s' "$val" | tr 'A-F' 'a-f')" ;; esac
      case $key in *[A-Z]*) key="$(printf '%s' "$key" | tr '[:upper:]' '[:lower:]')" ;; esac
      PAL_PAIRS="$PAL_PAIRS$key=$val"$'\n'
    fi
  done <"$1"
  LC_ALL=$old
  [ -n "$had" ] || unset LC_ALL
}

_pal_apply() {
  local catp=0 n pair key val
  for n in $PAL_CATPPUCCIN_ONLY; do
    case $'\n'"$PAL_PAIRS" in *$'\n'"$n"=*) catp=1 ;; esac
  done
  while IFS= read -r pair; do
    [ -n "$pair" ] || continue
    key="${pair%%=*}"
    val="${pair#*=}"
    if [ "$key" = sky ] && [ "$catp" = 0 ]; then
      printf -v "OB_D_sky" '%s' "$val"
    elif _pal_has "$PAL_CATPPUCCIN" "$key"; then
      printf -v "OB_C_$key" '%s' "$val"
    elif _pal_has "$PAL_HUES $PAL_ROLES" "$key"; then
      printf -v "OB_D_$key" '%s' "$val"
    else
      PAL_UNKNOWN="$PAL_UNKNOWN${PAL_UNKNOWN:+ }$key"
    fi
  done <<EOF2
$PAL_PAIRS
EOF2
}

# The current huemax theme (github.com/WernerVdM97/hue-maxxing) when it is installed, else
# empty. A relative XDG_STATE_HOME is invalid by the spec, so it is ignored, as huemax does.
_pal_huemax() {
  local state="${XDG_STATE_HOME:-}"
  case $state in /*) ;; *) state="$HOME/.local/state" ;; esac
  REPLY="$state/huemax/current/palette.env"
  [ -r "$REPLY" ] || REPLY=""
}

pal_load() {
  local file="${1:-}" item
  _pal_clear
  for item in $PAL_BUILTIN; do
    printf -v "OB_C_${item%%:*}" '%s' "${item#*:}"
  done
  if [ -z "$file" ]; then
    file="${ONEBAR_PALETTE:-}"
    # only ask tmux when there is a server to ask (never the default one by accident)
    if [ -z "$file" ] && { [ -n "${TMUX:-}" ] || [ -n "${ONEBAR_SOCKET:-}" ]; }; then
      file="$(ob_opt @onebar_palette)"
    fi
    if [ -z "$file" ]; then
      _pal_huemax
      file=$REPLY
    fi
  fi
  [ -n "$file" ] || return 0
  case $file in \~/*) file="$HOME/${file#\~/}" ;; esac
  if [ ! -r "$file" ] || [ -d "$file" ]; then
    PAL_ERROR="palette file not readable: $file"
    return 0
  fi
  PAL_SOURCE="$file"
  _pal_read "$file"
  _pal_apply
}

# The Catppuccin name (or fixed hex) behind a hue or role, per the spec 2.3 tables.
_pal_from() {
  case $1 in
    red) _PAL_FROM=red ;;
    coral) _PAL_FROM=flamingo ;;
    orange) _PAL_FROM=peach ;;
    amber) _PAL_FROM="$PAL_AMBER" ;;
    yellow) _PAL_FROM=yellow ;;
    lime) _PAL_FROM="$PAL_LIME" ;;
    green) _PAL_FROM=green ;;
    teal) _PAL_FROM=teal ;;
    cyan) _PAL_FROM=sky ;;
    sky) _PAL_FROM=sapphire ;;
    blue) _PAL_FROM=blue ;;
    indigo) _PAL_FROM=lavender ;;
    purple) _PAL_FROM=mauve ;;
    magenta) _PAL_FROM="$PAL_MAGENTA" ;;
    pink) _PAL_FROM=pink ;;
    rose) _PAL_FROM=maroon ;;
    bg_sunk) if [ -n "${OB_C_bar:-}" ]; then _PAL_FROM=bar; else _PAL_FROM=mantle; fi ;;
    bg) _PAL_FROM=base ;;
    surface_1) _PAL_FROM=surface0 ;;
    surface_2) _PAL_FROM=surface1 ;;
    surface_3) _PAL_FROM=surface2 ;;
    border) _PAL_FROM=overlay0 ;;
    fg) _PAL_FROM=text ;;
    fg_dim) _PAL_FROM=subtext0 ;;
    fg_mute) _PAL_FROM=overlay1 ;;
    fg_faint) _PAL_FROM=overlay0 ;;
    on_accent) _PAL_FROM=crust ;;
    accent) _PAL_FROM=peach ;;
    ok) _PAL_FROM=green ;;
    warn) _PAL_FROM=yellow ;;
    error) _PAL_FROM=red ;;
    info) _PAL_FROM=sapphire ;;
    muted) _PAL_FROM=overlay1 ;;
  esac
}

pal_is_name() {
  _pal_has "$PAL_HUES $PAL_ROLES" "$1"
}

pal_resolve() {
  local ref
  REPLY=""
  pal_is_name "$1" || return 1
  [ -n "$PAL_LOADED" ] || pal_load
  ref="OB_D_$1"
  if [ -n "${!ref:-}" ]; then
    REPLY="${!ref}"
    return 0
  fi
  _pal_from "$1"
  case $_PAL_FROM in
    "#"*) REPLY="$_PAL_FROM" ;;
    *)
      ref="OB_C_$_PAL_FROM"
      REPLY="${!ref}"
      ;;
  esac
}

# name=#hex for every hue and role, in spec order.
pal_dump() {
  local n
  for n in $PAL_HUES $PAL_ROLES; do
    pal_resolve "$n"
    printf '%s=%s\n' "$n" "$REPLY"
  done
}
