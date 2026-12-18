# shellcheck shell=bash disable=SC2034
# Copy mode mutes the whole bar (spec 4.4 and the old toggle-copy behaviour): accent
# background, every label in on_accent, no per-tile colours. It is generated from the tiles
# rather than written twice: the muted text is the normal text with its #[...] styles stripped,
# chosen live by the pane's mode, so a tile needs no plain-text twin and nothing is swapped on
# entering or leaving copy mode (tmux redraws the status line on a mode change by itself).

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# True while the pane is in a mode and the user has not turned muting off.
MU_COND='#{&&:#{!=:#{@onebar_copy_mute},off},#{pane_in_mode}}'

# REPLY = a format showing $1 normally and its muted text while MU_COND holds.
# $2 = on_accent hex, $3 = "bold" for a current tab.
mu_wrap() {
  local src="$1" on="$2" pre post=""
  pre="#[fg=$on]"
  if [ "${3:-}" = bold ]; then
    pre="$pre#[bold]"
    post="#[nobold]"
  fi
  REPLY="#{?$MU_COND,$pre#{s/ +/ /:#{s/#\\[[^]]*\\]//:$src}}$post,$src}"
}
