# shellcheck shell=bash
# onebar rebuild: read the tiles, render the bar, write the options and formats.
. "$ONEBAR_ROOT/lib/common.sh"
. "$ONEBAR_ROOT/lib/render.sh"
. "$ONEBAR_ROOT/lib/jobs.sh"
. "$ONEBAR_ROOT/lib/tabs.sh"
. "$ONEBAR_ROOT/lib/mute.sh"
. "$ONEBAR_ROOT/lib/prompt.sh"
. "$ONEBAR_ROOT/lib/rows.sh"
. "$ONEBAR_ROOT/lib/os.sh"

RB_JOBS=""
RB_JOB_NAMES=""

# tmux's own default row 0, kept once so the bar can sit on another row when a tile takes row 0.
_rb_main() {
  RB_MAIN="$(ob_opt @onebar__fmt_main)"
  [ -n "$RB_MAIN" ] || RB_MAIN="$(ob_tmux show -gv 'status-format[0]')"
  rd_set @onebar__fmt_main "$RB_MAIN"
}

# Queues the guarded job of the loaded tile, if it has one.
_rb_job() {
  local name="$1" job every
  tile_get job || return 0
  job="$REPLY"
  tile_get every
  every="$REPLY"
  jb_guard "$name" "$job" "$every"
  rd_set "@onebar__j_$name" "$REPLY"
  # the toggle gates the job too: a tile that is off must not keep running its job
  RB_JOBS="$RB_JOBS#{?#{!=:#{@onebar_$name},off},#{E:@onebar__j_$name},}"
  RB_JOB_NAMES="$RB_JOB_NAMES @onebar_job_${name}_at "
}

# The #() jobs already in status-right that onebar did not write (tmux-continuum's save,
# swarmdeck's fallback tick), concatenated. Onebar's own jobs live in hidden options, so every
# literal #() in status-right is foreign.
_rb_foreign() {
  local line
  RB_FOREIGN=""
  jb_foreign "$(ob_opt status-right)"
  while IFS= read -r line; do
    RB_FOREIGN="$RB_FOREIGN$line"
  done <<EOF2
$REPLY
EOF2
}

ob_rebuild() {
  local name opt left right right_all narrow top top_right has_top=0 cols tab_cols top_names
  if ! ob_tmux show -gqv @onebar_version >/dev/null 2>&1; then
    printf 'onebar: no tmux server to rebuild\n' >&2
    return 1
  fi
  # tile jobs reach the bundled helpers (bin/vitals) through ONEBAR_ROOT; opt-in tiles ship off
  ob_tmux set-environment -g ONEBAR_ROOT "$ONEBAR_ROOT"
  ob_tmux set -goq @onebar_vitals off
  ob_os_publish
  pal_load
  pal_resolve on_accent
  RD_ON="$REPLY"
  pal_resolve fg
  RD_FG="$REPLY"
  rd_surfaces
  RD_ICONS="$(ob_opt @onebar_icons)"
  ob_option_names
  rd_load_tiles
  RD_ARGS=()
  RD_SET=""
  RB_JOBS=""
  RB_JOB_NAMES=""
  _rb_main
  _rb_foreign
  cl_rebuild

  for name in $(printf '%s' "$RD_LIST" | cut -d' ' -f3); do
    rd_use_tile "$name"
    rd_tile_formats "$name"
    _rb_job "$name"
    rd_tile_blocks "$name" t
    tile_get side
    case $REPLY in right | top-right) rd_tile_blocks "$name" n ;; esac
  done

  rd_group left desc t after left
  left="$REPLY"
  # a wide client keeps top-right tiles on the top row; below the threshold they join the right group
  rd_group right asc t before right
  right="$REPLY"
  rd_group 'right|top-right' asc t before right
  right_all="$REPLY"
  rd_group 'right|top-right' asc n before none
  narrow="$REPLY"
  rd_group top desc t after none
  top="$REPLY"
  top_names="$RD_GROUP_NAMES"
  rd_group top-right asc t before none
  top_right="$REPLY"
  top_names="$top_names${top_names:+${RD_GROUP_NAMES:+ }}$RD_GROUP_NAMES"
  [ -z "$top_names" ] || has_top=1

  cols="$(ob_opt @onebar_narrow_cols)"
  [ -n "$cols" ] || { cols=80; rd_set @onebar_narrow_cols 80; }

  # tmux's defaults (10 and 40 cells) would clip any real group
  [ "$(ob_opt status-left-length)" != 10 ] || rd_set status-left-length 100
  [ "$(ob_opt status-right-length)" != 40 ] || rd_set status-right-length 200

  tb_formats
  rd_set @onebar__wsf "$TB_INACTIVE"
  rd_set @onebar__wcf "$TB_ACTIVE"
  tab_cols="$(ob_opt @onebar_tab_narrow_cols)"
  [ -n "$tab_cols" ] || rd_set @onebar_tab_narrow_cols "$TB_NARROW_COLS"
  [ -n "$(ob_opt @onebar_tab_name)" ] || rd_set @onebar_tab_name '#W'
  rd_set @onebar__top_tiles "$top_names"
  # for bin/vitals, which draws its own text blocks
  rd_set @onebar__text_bg "$RD_S1"

  rd_set @onebar_left "$left"
  rd_set @onebar_right "$right"
  rd_set @onebar_right_all "$right_all"
  rd_set @onebar_right_narrow "$narrow"
  rd_set @onebar_top "$top"
  rd_set @onebar_top_right "$top_right"

  # Live conditions. `stack` is the default, so an unset or unknown @onebar_wrap stacks.
  local stack='#{&&:#{!=:#{@onebar_wrap},shed},#{!=:#{@onebar_wrap},clip}}'
  local narrow_c='#{e|<:#{client_width},#{@onebar_narrow_cols}}'
  local wide_c='#{e|>=:#{client_width},#{@onebar_narrow_cols}}'
  local on="$RD_ON" m_left m_right m_right_all m_narrow m_top m_top_right
  mu_wrap '#{E:@onebar_left}' "$on"; m_left="$REPLY"
  mu_wrap '#{E:@onebar_right}' "$on"; m_right="$REPLY"
  mu_wrap '#{E:@onebar_right_all}' "$on"; m_right_all="$REPLY"
  mu_wrap '#{E:@onebar_right_narrow}' "$on"; m_narrow="$REPLY"
  mu_wrap '#{E:@onebar_top}' "$on"; m_top="$REPLY"
  mu_wrap '#{E:@onebar_top_right}' "$on"; m_top_right="$REPLY"
  pal_resolve accent
  rd_set status-style "bg=#{?$MU_COND,$REPLY,$RD_BG},fg=#{?$MU_COND,$on,$RD_FG}"
  rd_set status-left "$m_left"
  # the jobs sit outside the width switch, so a narrow client, whose group is on row 2, still runs them
  rd_set status-right "$RB_JOBS#{?$narrow_c,#{?$stack,,$m_right_all},$m_right}$RB_FOREIGN"
  mu_wrap '#{E:@onebar__wsf}' "$on"
  rd_set window-status-format "$REPLY"
  mu_wrap '#{E:@onebar__wcf}' "$on" bold
  rd_set window-status-current-format "$REPLY"
  # a bell reverses the tab (its padding is TB_PAD in tabs.sh); activity alone is not marked
  rd_set window-status-bell-style reverse
  rd_set window-status-activity-style default
  if mu_rename "$(ob_opt automatic-rename-format)"; then
    rd_set automatic-rename-format "$REPLY"
  fi
  pr_rebuild
  if [ "$has_top" = 1 ]; then
    # The top row exists while a top tile shows (ob_rows sets `status` to 2 then); `status` is
    # read back here so a stale row count never leaves the bar undrawn.
    local top_on="#{&&:$wide_c,#{||:#{E:@onebar_top},#{E:@onebar_top_right}}}"
    rd_set 'status-format[0]' "#{?#{&&:$top_on,#{==:#{status},2}},$m_top#[align=right]$m_top_right,$RB_MAIN}"
    rd_set 'status-format[1]' "#{?$top_on,$RB_MAIN,#{?#{&&:$stack,$narrow_c},#[align=right]$m_narrow,}}"
  else
    rd_set 'status-format[0]' "$RB_MAIN"
    rd_set 'status-format[1]' "#{?#{&&:$stack,$narrow_c},#[align=right]$m_narrow,}"
  fi

  # options of tiles that are gone: hidden blocks first, then job stamps. A job still running
  # checks its @onebar__j_ option after stamping (jb_guard), so it must be gone before the stamp.
  for opt in $OB_OPT_NAMES; do
    case $opt in
      @onebar__*) case "$RD_SET" in *" $opt "*) ;; *) rd_unset "$opt" ;; esac ;;
    esac
  done
  for opt in $OB_OPT_NAMES; do
    case $opt in
      @onebar_job_*_at) case "$RB_JOB_NAMES" in *" $opt "*) ;; *) rd_unset "$opt" ;; esac ;;
    esac
  done
  rd_flush
  ob_rows
}
