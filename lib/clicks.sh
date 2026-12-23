# shellcheck shell=bash disable=SC2034
# Clicks on tiles. A tile's `click` key is a tmux command, run for the client that clicked.
#
# Such a tile is drawn inside a mouse range of its own, so tmux reports a click on it as
# MouseDown1Status with `_<name>` in #{mouse_status_range}. One binding serves every tile and never
# changes: it runs what the format @onebar__clicked gives, the clicked tile's @onebar__c_<name>, or
# what the key did before when that is empty. The commands stay in options, outside the binding, so
# no tile can break it or a click on a tab.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# the first tmux with ranges of our own naming
CL_MIN_TMUX=3.4
# tmux keeps 15 bytes of a range name. The `_` keeps a tile called `window` or `session` apart from
# tmux's own ranges.
CL_NAME_MAX=14

CL_NAMES=""
CL_STATE=none
CL_OWNER=""
CL_BOUND=""
CL_VERSION=""

# true when the running server has user ranges. CL_VERSION is empty without a server.
cl_supported() {
  [ -n "$CL_VERSION" ] || CL_VERSION="$(ob_tmux display -p '#{version}' 2>/dev/null)"
  [ -n "$CL_VERSION" ] || return 1
  [[ $CL_VERSION =~ ([0-9]+)\.([0-9]+) ]] || return 0
  ob_version_ge "${BASH_REMATCH[1]}.${BASH_REMATCH[2]}" "$CL_MIN_TMUX"
}

# Adds tile $1 with the click command $2 to CL_NAMES, or fails with the reason in REPLY. tmux itself
# parses the command, as a binding in a table nothing uses.
cl_add() {
  local name="$1" cmd="$2" err
  if [ ${#name} -gt $CL_NAME_MAX ]; then
    REPLY="the name of a clickable tile has at most $CL_NAME_MAX characters"
    return 1
  fi
  if cl_supported; then
    case $cmd in *';') cmd="${cmd%;}\;" ;; esac
    if ! err="$(ob_tmux bind-key -T onebar-check x "$cmd" ';' unbind-key -aq -T onebar-check 2>&1)"; then
      REPLY="${err%%$'\n'*}"
      return 1
    fi
  fi
  CL_NAMES="$CL_NAMES${CL_NAMES:+ }$name"
}

# Sets CL_BOUND, what a left click on the status line runs now, and REPLY, whose it is:
#   default  tmux's own
#   ours     bound by onebar
#   wired    the user's, with onebar's line in it (cl_line)
#   user     the user's
_cl_owner() {
  CL_BOUND="$(ob_tmux list-keys -T root 2>/dev/null |
    sed -n 's/^bind-key  *\(-r  *\)\{0,1\}-T root  *MouseDown1Status  *//p')"
  case $CL_BOUND in
    'select-window -t =' | 'switch-client -t =') REPLY=default ;;
    *@onebar__clicked*) REPLY=ours ;;
    *@onebar_clicked*) REPLY=wired ;;
    *) REPLY=user ;;
  esac
}

# Sets CL_STATE from the tiles in CL_NAMES, and CL_OWNER:
#   none  no tile has a click
#   off   @onebar_click is off
#   old   this tmux has no user ranges
#   user  the user bound the key
#   on    clicks work
cl_state() {
  _cl_owner
  CL_OWNER="$REPLY"
  if [ "$(ob_opt @onebar_click)" = off ]; then
    CL_STATE=off
  elif [ -z "$CL_NAMES" ]; then
    CL_STATE=none
  elif ! cl_supported; then
    CL_STATE=old
  elif [ "$CL_OWNER" = user ]; then
    CL_STATE=user
  else
    CL_STATE=on
  fi
}

# REPLY = the binding a user with one of their own needs, their command kept as the last part.
cl_line() {
  # list-keys writes `a \; b`, which is `a ; b` inside braces
  local sep=' \; '
  REPLY="bind -T root MouseDown1Status if -F '#{E:@onebar_clicked}' { run -C '#{E:@onebar_clicked}' }"
  [ -z "$CL_BOUND" ] || REPLY="$REPLY { ${CL_BOUND//"$sep"/ ; } }"
}

# Queues the commands, and takes the key or hands it back. Afterwards CL_NAMES holds the tiles to
# draw with a range: with the key in other hands a range would only take clicks away from it.
cl_rebuild() {
  local name pick="" was
  cl_state
  if [ "$CL_STATE" != on ]; then
    CL_NAMES=""
    case $OB_OPT_NAMES in *@onebar_clicked*) rd_unset @onebar_clicked ;; esac
    if [ "$CL_OWNER" = ours ]; then
      case $CL_BOUND in *'select-window -t ='*) was=select-window ;; *) was=switch-client ;; esac
      ob_tmux bind-key -T root MouseDown1Status "$was" -t =
    fi
    return 0
  fi
  for name in $CL_NAMES; do
    rd_use_tile "$name"
    tile_get click
    rd_set "@onebar__c_$name" "$REPLY"
    pick="$pick#{?#{==:#{mouse_status_range},_$name},#{@onebar__c_$name},}"
  done
  rd_set @onebar__clicked "$pick"
  rd_set @onebar_clicked '#{E:@onebar__clicked}'
  [ "$CL_OWNER" = default ] || return 0
  ob_tmux bind-key -T root MouseDown1Status if-shell -F '#{E:@onebar__clicked}' \
    "run-shell -C '#{E:@onebar__clicked}'" "$CL_BOUND"
}

# REPLY = $2 drawn as tile $1's click target. $3 = the range around it (left, right or none), which
# has to be opened again: `norange` closes that one too.
cl_wrap() {
  local after='#[norange]'
  case " $CL_NAMES " in
    *" $1 "*)
      [ "$3" = none ] || after="#[range=$3]"
      REPLY="#[range=user|_$1]$2$after"
      ;;
    *) REPLY="$2" ;;
  esac
}
