# shellcheck shell=bash
# How many status rows each session gets (spec 4.6): 2 when a top or top-right tile shows, or under
# `stack` when the session's narrowest client is below @onebar_narrow_cols; otherwise 1.
# The count is a session option while the width is per client, so a session on a phone and a
# desktop takes its narrowest client and each client lays its own rows out in the formats.
#
# Runs from the client hooks and at the end of a rebuild; it only reads clients and options.
# Setting `status` resizes panes, which fires client-resized again, so the "already correct"
# check is what stops a loop. Sessions whose name starts with `_` are never touched (the same
# ones the session tile does not count).

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# true when a top or top-right tile shows: not switched off, and its `when` (when it has one
# without a #() job, which a plain expansion cannot run) is true
_rw_top_on() {
  local name when
  for name in $(ob_opt @onebar__top_tiles); do
    [ "$(ob_opt "@onebar_$name")" = off ] && continue
    when="$(ob_opt "@onebar__w_$name")"
    case $when in
      '' | *'#('*) return 0 ;;
    esac
    case "$(ob_tmux display -p "#{E:@onebar__w_$name}" 2>/dev/null)" in
      '' | 0) ;;
      *) return 0 ;;
    esac
  done
  return 1
}

ob_rows() {
  local cols wrap top=0 sess want have
  cols="$(ob_opt @onebar_narrow_cols)"
  [ -n "$cols" ] || cols=80
  wrap="$(ob_opt @onebar_wrap)"
  [ -n "$wrap" ] || wrap=stack
  _rw_top_on && top=1

  # every session with its narrowest client's width (9999 when nothing is attached)
  {
    ob_tmux list-sessions -F '#{session_name} 9999' 2>/dev/null
    ob_tmux list-clients -F '#{client_session} #{client_width}' 2>/dev/null
  } | LC_ALL=C sort -k1,1 -k2,2n | awk '!seen[$1]++' |
    while read -r sess width; do
      case $sess in _*) continue ;; esac # popup sessions such as _peek keep one row
      want=on
      if [ "$top" = 1 ]; then
        want=2
      elif [ "$wrap" = stack ] && [ "$width" -lt "$cols" ]; then
        want=2
      fi
      have="$(ob_tmux show -qAv -t "=$sess:" status 2>/dev/null)"
      case $have in
        off | 0) continue ;; # a bar someone turned off stays off
        on | 1) have=on ;;
      esac
      [ "$have" = "$want" ] || ob_tmux set -t "=$sess:" status "$want"
    done
}
