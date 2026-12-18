# shellcheck shell=bash disable=SC2034
# Where tiles come from (spec 4.3). Later sources win on a name clash:
#   bundled, registry, TPM plugins, providers, user.
#
#   ob_discover     sets OB_TILES: one "\nname<TAB>source<TAB>path" segment per tile, and
#                   OB_DISC_SKIPS: "\nname<TAB>reason" for registry entries that gave no tile
#
# A registry entry (registry/<name>) says how to ask a tool for its tile: `detect` (a command
# that must succeed), `tile` (a command printing the tile) and `homepage`. The output is cached
# until the next rebuild, so `onebar list` and `doctor` never run the tool again: with
# ONEBAR_USE_CACHE=1 a cached tile is reused, otherwise it is regenerated.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

OB_TILES=""
OB_DISC_SKIPS=""

_dc_add() {
  local name="$1" source="$2" path="$3" pre rest post=""
  case "$OB_TILES" in
    *$'\n'"$name"$'\t'*)
      pre="${OB_TILES%%$'\n'"$name"$'\t'*}"
      rest="${OB_TILES#*$'\n'"$name"$'\t'}"
      case $rest in *$'\n'*) post=$'\n'"${rest#*$'\n'}" ;; esac
      OB_TILES="$pre$post"
      ;;
  esac
  OB_TILES="$OB_TILES"$'\n'"$name"$'\t'"$source"$'\t'"$path"
}

_dc_dir() {
  local source="$1" dir="$2" f base
  [ -d "$dir" ] || return 0
  for f in "$dir"/*.tile; do
    [ -f "$f" ] || continue
    base="${f##*/}"
    _dc_add "${base%.tile}" "$source" "$f"
  done
}

_dc_skip() {
  OB_DISC_SKIPS="$OB_DISC_SKIPS"$'\n'"$1"$'\t'"$2"
}

# Reads detect, tile and homepage from a registry file into DC_DETECT, DC_TILE, DC_HOME.
_dc_read_entry() {
  local line key val
  DC_DETECT=""
  DC_TILE=""
  DC_HOME=""
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    [[ $line =~ ^[[:space:]]*([a-z]+)[[:space:]]*=(.*)$ ]] || continue
    key="${BASH_REMATCH[1]}"
    val="${BASH_REMATCH[2]}"
    val="${val#"${val%%[![:space:]]*}"}"
    val="${val%"${val##*[![:space:]]}"}"
    case $key in
      detect) DC_DETECT="$val" ;;
      tile) DC_TILE="$val" ;;
      homepage) DC_HOME="$val" ;;
    esac
  done <"$1"
}

# ONEBAR_REGISTRY_DIR points the registry elsewhere, so the tests never write into the repo.
_dc_registry() {
  local entry name cache out
  cache="${XDG_CACHE_HOME:-$HOME/.cache}/onebar/registry"
  for entry in "${ONEBAR_REGISTRY_DIR:-$ONEBAR_ROOT/registry}"/*; do
    [ -f "$entry" ] || continue
    name="${entry##*/}"
    _dc_read_entry "$entry"
    if [ -z "$DC_DETECT" ] || [ -z "$DC_TILE" ]; then
      _dc_skip "$name" "registry entry needs detect and tile"
      continue
    fi
    if [ -n "${ONEBAR_USE_CACHE:-}" ] && [ -f "$cache/$name.tile" ]; then
      _dc_add "$name" registry "$cache/$name.tile"
      continue
    fi
    if ! sh -c "$DC_DETECT" >/dev/null 2>&1; then
      rm -f "$cache/$name.tile"
      _dc_skip "$name" "not detected ($DC_DETECT failed)${DC_HOME:+, see $DC_HOME}"
      continue
    fi
    if ! out="$(sh -c "$DC_TILE" 2>/dev/null)" || [ -z "$out" ]; then
      rm -f "$cache/$name.tile"
      _dc_skip "$name" "tile command gave no tile ($DC_TILE)"
      continue
    fi
    mkdir -p "$cache"
    printf '%s\n' "$out" >"$cache/$name.tile.tmp" && mv "$cache/$name.tile.tmp" "$cache/$name.tile"
    _dc_add "$name" registry "$cache/$name.tile"
  done
}

ob_discover() {
  local plugins plugin
  OB_TILES=""
  OB_DISC_SKIPS=""
  # ONEBAR_BUNDLED_TILES points the bundled source elsewhere (the tests use an empty folder)
  _dc_dir bundled "${ONEBAR_BUNDLED_TILES:-$ONEBAR_ROOT/tiles}"
  _dc_registry
  plugins="${TMUX_PLUGIN_MANAGER_PATH:-$HOME/.tmux/plugins}"
  for plugin in "${plugins%/}"/*/; do
    [ -d "$plugin" ] || continue
    _dc_dir plugin "${plugin}tiles"
  done
  _dc_dir provider "${XDG_DATA_HOME:-$HOME/.local/share}/onebar/tiles"
  _dc_dir user "${XDG_CONFIG_HOME:-$HOME/.config}/onebar/tiles"
}
