# shellcheck shell=bash disable=SC2034
# Clicks on tiles. A tile's `click` key is a tmux command, run for the client that clicked.
#
# Such a tile is drawn inside a mouse range of its own, so tmux reports a click on it as
# MouseDown1Status with `_<name>` in #{mouse_status_range}. One binding serves every tile and never
# changes: it runs what the format @onebar__clicked gives, the clicked tile's @onebar__c_<name>, or
# what the key did before when that is empty. The commands stay in options, outside the binding, so
# no tile can break it or a click on a tab.
#
# The range also turns the wheel and the other buttons on the tile from keys tmux leaves unbound
# (WheelUpStatusRight) into ones that act on the current window (WheelUpStatus). While a tile has a
# range, those run their default only outside the clickable tiles.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# the first tmux with ranges of our own naming
CL_MIN_TMUX=3.4
# tmux keeps 15 bytes of a range name. The `_` keeps a tile called `window` or `session` apart from
# tmux's own ranges.
CL_NAME_MAX=14
# tmux's other defaults for the status line, and the format that is true outside the clickable tiles
CL_OTHERS="WheelUpStatus WheelDownStatus MouseDown3Status M-MouseDown3Status C-MouseDown1Status"
CL_OUTSIDE='#{?#{E:@onebar__clicked},,1}'

CL_NAMES=""
CL_STATE=none
CL_OWNER=""
CL_BOUND=""
CL_KEYS=""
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
  local name="$1" cmd="$2" err opt="@onebar_$1_click" nl=$'\n' one
  # An option of more than one line arrives here cut off or, in the C locale, with `_` for the line
  # ends, so tmux is asked.
  case $OB_OPT_NAMES in
    *"$opt"*)
      one="$(ob_tmux display -p "#{==:#{s/$nl//:$opt},#{$opt}}" 2>/dev/null)"
      if [ "$one" = 0 ]; then
        REPLY="$opt has more than one line, put the commands on one with ; between them"
        return 1
      fi
      ;;
  esac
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

# Sets CL_KEYS, the root key table, CL_BOUND, what a left click on the status line runs now, and
# REPLY, whose it is:
#   default  tmux's own
#   ours     bound by onebar
#   wired    the user's, with onebar's line in it (cl_line)
#   user     the user's
_cl_owner() {
  CL_KEYS="$(ob_tmux list-keys -T root 2>/dev/null)"
  CL_BOUND="$(printf '%s\n' "$CL_KEYS" |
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

# true when the key has gone to the user since the ranges were drawn, as with a binding that comes
# after onebar's line in tmux.conf
cl_lost() {
  [ -n "$(ob_opt @onebar__clicked)" ] || return 1
  _cl_owner
  [ "$REPLY" = user ]
}

# true when $2 is what tmux has on key $1 by itself. The menu's text depends on the version, so it
# goes by its title and the entry that kills the window.
_cl_default() {
  case $1:$2 in
    *' \; '*) return 1 ;;
    WheelUpStatus:previous-window | WheelDownStatus:next-window | C-MouseDown1Status:'swap-window -t @') ;;
    *MouseDown3Status:'display-menu '*'#{window_index}:#{window_name}'*' Kill X { kill-window }'*) ;;
    *) return 1 ;;
  esac
}

# Keeps the keys in CL_OTHERS off the clickable tiles ($1 = on) or gives them back. Only tmux's own
# commands are taken, word for word, so giving back is cutting the test off again.
_cl_others() {
  local line key cmd
  while IFS= read -r line; do
    [[ $line =~ ^bind-key\ +(-r\ +)?-T\ root\ +([^ ]+)\ +(.*)$ ]] || continue
    key="${BASH_REMATCH[2]}"
    cmd="${BASH_REMATCH[3]}"
    case " $CL_OTHERS " in *" $key "*) ;; *) continue ;; esac
    case $1:$cmd in
      on:*@onebar__clicked*) continue ;;
      off:*@onebar__clicked*)
        cmd="${cmd#*' { '}"
        cmd="${cmd%' }'}"
        ;;
      on:*)
        _cl_default "$key" "$cmd" || continue
        cmd="if-shell -F '$CL_OUTSIDE' { $cmd }"
        ;;
      *) continue ;;
    esac
    ob_tmux bind-key -T root "$key" "$cmd" </dev/null
  done <<EOF2
$CL_KEYS
EOF2
}

# REPLY = the binding a user with one of their own needs, their command kept as the last part.
cl_line() {
  # list-keys writes `a \; b`, which is `a ; b` inside braces
  local sep=' \; '
  REPLY="bind -T root MouseDown1Status if -F '#{E:@onebar_clicked}' { run -C '#{E:@onebar_clicked}' }"
  [ -z "$CL_BOUND" ] || REPLY="$REPLY { ${CL_BOUND//"$sep"/ ; } }"
}

# Queues the commands, and takes the keys or hands them back. Afterwards CL_NAMES holds the tiles to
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
    _cl_others off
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
  _cl_others on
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
