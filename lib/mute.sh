# shellcheck shell=bash disable=SC2034
# Copy mode mutes the whole bar (spec 4.4 and the old toggle-copy behaviour): accent
# background, every label in on_accent, no per-tile colours. It is generated from the tiles
# rather than written twice: the muted text is the normal text with its #[...] styles stripped,
# chosen live by the pane's mode, so a tile needs no plain-text twin and nothing is swapped on
# entering or leaving copy mode (tmux redraws the status line on a mode change by itself).
# Only colours change: the text keeps every space, so nothing on the bar moves.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# True while the session's current window shows copy or view mode in its active pane and the user
# has not turned muting off. The W: loop finds that window from any tab: a plain #{pane_mode} in
# a tab's format is the tab's own window. A picker or a clock is not copy mode.
MU_COND='#{&&:#{!=:#{@onebar_copy_mute},off},#{W:,#{||:#{==:#{pane_mode},copy-mode},#{==:#{pane_mode},view-mode}}}}'

# Every #[...] but the mouse ranges, so a tile can be clicked while the bar is muted. (No lookahead
# in a POSIX pattern, hence the spelling out of "not `ra` and not `nora`".)
MU_STYLES='#\[([^]rn]|r[^]a]|n[^]o]|no[^]r]|nor[^]a])[^]]*\]'

# REPLY = a format showing $1 normally and its muted text while MU_COND holds.
# $2 = on_accent hex, $3 = "bold" for a current tab.
mu_wrap() {
  local src="$1" on="$2" pre post=""
  pre="#[fg=$on]"
  if [ "${3:-}" = bold ]; then
    pre="$pre#[bold]"
    post="#[nobold]"
  fi
  REPLY="#{?$MU_COND,$pre#{s/$MU_STYLES//:$src}$post,$src}"
}

# tmux names an automatic window after its focused pane, and `[tmux]` in any mode, so its tab
# resizes when either changes. REPLY = a format that follows the window's first pane instead; fails
# when $1 is neither tmux's default nor an older onebar's value, so a user's own is kept.
mu_rename() {
  case $1 in
    '#{?pane_in_mode,[tmux],#{pane_current_command}}#{?pane_dead,[dead],}') ;;
    '#{pane_current_command}#{?pane_dead,[dead],}') ;;
    *) return 1 ;;
  esac
  REPLY='#{P:#{?#{==:#{pane_index},#{pane-base-index}},#{pane_current_command}#{?pane_dead,[dead],},}}'
}
