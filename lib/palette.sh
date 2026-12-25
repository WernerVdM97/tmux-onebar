# shellcheck shell=bash disable=SC2034
# Hue and role names to hex (spec 2.3). Built-in Catppuccin Mocha, then an optional palette
# file on top. bash 3.2: no associative arrays, so values live in OB_P_<hue or role name>.
#
#   pal_load [file]     build the table (file, else $ONEBAR_PALETTE, else @onebar_palette,
#                       else the current huemax theme)
#   pal_resolve NAME    sets REPLY to #rrggbb; returns 1 for a name that is not a hue or role
#   pal_text TEXT OWN [ON]
#                       sets REPLY to TEXT with fg=@name (bg, us, fill) in its #[...] styles as
#                       #rrggbb, @color as OWN; returns 1 with REPLY = a name that is not a hue or
#                       role. With ON the text sits on OWN: every @name is ON, or OWN behind it
#
# Other palettes' names (mauve, nord8) are huemax's to translate, not ours.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

PAL_HUES="red coral orange amber yellow lime green teal cyan sky blue indigo purple magenta pink rose"
PAL_ROLES="bg_sunk bg surface_1 surface_2 surface_3 border fg fg_dim fg_mute fg_faint on_accent accent ok warn error info muted"
# Catppuccin Mocha as huemax resolves it
PAL_BUILTIN="red:#f38ba8 coral:#f2cdcd orange:#fab387 amber:#facb97 yellow:#f9e2af lime:#d8e29d green:#a6e3a1 teal:#94e2d5 cyan:#89dceb sky:#74c7ec blue:#89b4fa indigo:#b4befe purple:#cba6f7 magenta:#e4b3ee pink:#f5c2e7 rose:#eba0ac bg_sunk:#181825 bg:#1e1e2e surface_1:#313244 surface_2:#45475a surface_3:#585b70 border:#6c7086 fg:#cdd6f4 fg_dim:#a6adc8 fg_mute:#7f849c fg_faint:#6c7086 on_accent:#11111b accent:#fab387 ok:#a6e3a1 warn:#f9e2af error:#f38ba8 info:#74c7ec muted:#7f849c"
# What a role takes from the file when the file has no value for the role itself, as in huemax
PAL_ROLE_FROM="accent:orange ok:green warn:yellow error:red info:cyan muted:fg_mute on_accent:bg_sunk"
PAL_HUEMAX_DOCS="https://github.com/WernerVdM97/hue-maxxing/blob/main/docs/themes.md#palettes-from-elsewhere"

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
  local item
  for item in $PAL_BUILTIN; do
    printf -v "OB_P_${item%%:*}" '%s' "${item#*:}"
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

_pal_in_file() {
  case $'\n'"$PAL_PAIRS" in *$'\n'"$1"=*) return 0 ;; esac
  return 1
}

# A whole palette in Catppuccin's names, by huemax's rule. It is left alone: red, green or sky from
# it on our built-in greys would be neither theme.
_pal_is_catppuccin() {
  _pal_in_file bg && _pal_in_file fg && return 1
  _pal_in_file base && _pal_in_file text
}

_pal_apply() {
  local item pair key from
  while IFS= read -r pair; do
    [ -n "$pair" ] || continue
    key="${pair%%=*}"
    if _pal_has "$PAL_HUES $PAL_ROLES" "$key"; then
      printf -v "OB_P_$key" '%s' "${pair#*=}"
    else
      PAL_UNKNOWN="$PAL_UNKNOWN${PAL_UNKNOWN:+ }$key"
    fi
  done <<EOF2
$PAL_PAIRS
EOF2
  for item in $PAL_ROLE_FROM; do
    key="${item%%:*}" from="${item#*:}"
    if _pal_in_file "$from" && ! _pal_in_file "$key"; then
      from="OB_P_$from"
      printf -v "OB_P_$key" '%s' "${!from}"
    fi
  done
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
  local file="${1:-}"
  _pal_clear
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
  _pal_read "$file"
  if _pal_is_catppuccin; then
    PAL_MODE="dark"
    PAL_ERROR="$file has Catppuccin's colour names, which huemax reads: $PAL_HUEMAX_DOCS"
    return 0
  fi
  PAL_SOURCE="$file"
  _pal_apply
}

pal_is_name() {
  _pal_has "$PAL_HUES $PAL_ROLES" "$1"
}

pal_resolve() {
  local ref
  REPLY=""
  pal_is_name "$1" || return 1
  [ -n "$PAL_LOADED" ] || pal_load
  ref="OB_P_$1"
  REPLY="${!ref}"
}

pal_text() {
  local open='#[' rest="$1" own="$2" on="${3:-}" out="" style attr name
  while case $rest in *"$open"*) ;; *) false ;; esac; do
    out="$out${rest%%"$open"*}$open"
    rest="${rest#*"$open"}"
    style="${rest%%"]"*}"
    rest="${rest#"$style"}"
    while case $style in *=@*) ;; *) false ;; esac; do
      attr="${style%%=@*}"
      style="${style#*=@}"
      out="$out$attr="
      case $attr in
        *fg | *bg | *us | *fill) ;;
        *) out="$out@"; continue ;;
      esac
      name="${style%%[, #\}]*}"
      style="${style#"$name"}"
      if [ "$name" = color ]; then
        REPLY="$own"
      elif ! pal_resolve "$name"; then
        REPLY="$name"
        return 1
      fi
      if [ -n "$on" ]; then
        case $attr in *bg | *fill) REPLY="$own" ;; *) REPLY="$on" ;; esac
      fi
      out="$out$REPLY"
    done
    out="$out$style"
  done
  REPLY="$out$rest"
}

# name=#hex for every hue and role, in spec order.
pal_dump() {
  local n
  for n in $PAL_HUES $PAL_ROLES; do
    pal_resolve "$n"
    printf '%s=%s\n' "$n" "$REPLY"
  done
}
