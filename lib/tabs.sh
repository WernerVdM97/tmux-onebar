# shellcheck shell=bash disable=SC2034
# Window tabs (spec 4.5). Providers set window options; onebar owns every style.
#
#   @onebar_tab_icon, @onebar_tab_icon_plain   "colour:glyphs" tokens before the title
#   @onebar_tab_text                           replacement title
#   @onebar_tab_name (global)                  the title format when a window has no @onebar_tab_text
#   @onebar_tab_note                           dim text after the title
#
# tmux formats cannot loop over tokens, so the colour names are resolved by a chain of
# s/// substitutions built here at rebuild from the palette. Provider text is cleaned first:
# `#[...]` is stripped and a stray `#[` loses its `#`, so a provider can never restyle the bar.
# (Not escaped as `##[`: tmux 3.8 unescapes s/// arguments first, which turns it back into `#[`.)
# The patterns avoid backreferences and a bare colon, which tmux's modifier parser does not
# pass through (a colon is written `[#:]`). Styles are written as separate #[..] groups, never
# with a comma, so they can sit in a conditional branch.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
. "$(dirname "${BASH_SOURCE[0]}")/palette.sh"

TB_NARROW_COLS=63

# REPLY = a format giving window option $1 without provider styles.
_tb_clean() {
  REPLY="#{s/#+\\[/[/:#{s/#\\[[^]]*\\]//:#{$1}}}"
}

# REPLY = the icon tokens of window option $1, each styled, starting with a space.
# $2 = the tab's normal colour (hex): a token without `colour:` shows in it.
_tb_icons() {
  local normal="$2" chain name hex
  _tb_clean "$1"
  chain="#{s/ / #[fg=$normal]/: $REPLY}"
  for name in $PAL_HUES $PAL_ROLES; do
    pal_resolve "$name"
    hex="$REPLY"
    chain="#{s/\\[fg=$normal\\]${name}[#:]/[fg=$hex]/:$chain}"
  done
  REPLY="$chain"
}

# REPLY = the icon part of a tab: a space, the tokens and a space, or one space when the
# provider set none. Plain mode (@onebar_icons plain, or a client under the tab width) reads
# the plain option only: a Nerd glyph never reaches a narrow client.
_tb_icon_part() {
  local normal="$1" nerd plain
  _tb_icons @onebar_tab_icon "$normal"
  nerd="#{?#{@onebar_tab_icon},$REPLY #[fg=$normal], }"
  _tb_icons @onebar_tab_icon_plain "$normal"
  plain="#{?#{@onebar_tab_icon_plain},$REPLY #[fg=$normal], }"
  REPLY="#{?#{||:#{==:#{@onebar_icons},plain},#{e|<:#{client_width},#{@onebar_tab_narrow_cols}}},$plain,$nerd}"
}

# $1 = colour of the note. REPLY = the title and note.
_tb_title_note() {
  local title note
  _tb_clean @onebar_tab_text
  title="#{?#{@onebar_tab_text},$REPLY,"
  _tb_clean "E:@onebar_tab_name"
  title="$title#{?#{E:@onebar_tab_name},$REPLY,#{window_name}}}"
  _tb_clean @onebar_tab_note
  note="#{?#{@onebar_tab_note}, #[fg=$1]#[nobold]$REPLY,}"
  REPLY="$title$note"
}

# Sets window-status-format and window-status-current-format. Needs the palette loaded.
tb_formats() {
  local on mute s1 accent sunk dim faint inactive active
  pal_resolve on_accent; on="$REPLY"
  pal_resolve fg_mute; mute="$REPLY"
  s1="${RD_TAB:-}"
  [ -n "$s1" ] || { pal_resolve surface_1; s1="$REPLY"; }
  pal_resolve accent; accent="$REPLY"
  sunk="${RD_BG:-}"
  [ -n "$sunk" ] || { pal_resolve bg_sunk; sunk="$REPLY"; }
  pal_resolve fg_dim; dim="$REPLY"
  pal_resolve fg_faint; faint="$REPLY"

  _tb_icon_part "$mute"
  inactive="#[fg=$on]#[bg=$mute] #I #[fg=$mute]#[bg=$s1]$REPLY"
  _tb_title_note "$faint"
  inactive="$inactive$REPLY "

  _tb_icon_part "$accent"
  active="#[fg=$on]#[bg=$accent]#[bold] #I #[fg=$accent]#[bg=$sunk]$REPLY"
  _tb_title_note "$dim"
  active="$active$REPLY#[nobold] "

  TB_INACTIVE="$inactive"
  TB_ACTIVE="$active"
}
