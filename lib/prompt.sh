# shellcheck shell=bash disable=SC2034
# The command prompt, the prompts tmux opens itself and display-message, drawn as part of the bar:
# a block that names the mode, then the input or the text on a calm surface over the whole row.
#
#   purple  type something (` cmd ` for `prefix :`, else the prompt's own label)
#   warn    answer y or n
#   info    a message, nothing to answer
#
# tmux 3.7 added message-format, which makes the block possible. Older versions draw a prompt in one
# style, so there it is only the filled row. The typed text always takes its colours straight from
# message-style (message-command-style in vi command mode), which 3.7 reads without expanding
# formats, so these are plain values written at rebuild.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
. "$(dirname "${BASH_SOURCE[0]}")/palette.sh"

PR_OPTS="message-style message-command-style message-format"

# nf-md console_line, form_textbox, magnify, help_circle, information
PR_I_CMD=$'\xf3\xb0\x9e\xb7'
PR_I_INPUT=$'\xf3\xb0\x98\x8e'
PR_I_SEARCH=$'\xf3\xb0\x8d\x89'
PR_I_ASK=$'\xf3\xb0\x8b\x97'
PR_I_MSG=$'\xf3\xb0\x8b\xbc'

# Whose value tmux option $1 holds. REPLY = none (this tmux has no such option), ours, default or user.
_pr_owner() {
  local both now last="" default
  REPLY=none
  # one call, so a rebuild running at the same time cannot change one of the two in between
  both="$(ob_tmux show -gv "$1" ';' show -gqv "@onebar__last_$1" 2>/dev/null)" || return 0
  now="${both%%$'\n'*}"
  case $both in *$'\n'*) last="${both#*$'\n'}" ;; esac
  REPLY=ours
  [ -z "$last" ] || [ "$now" != "$last" ] || return 0
  # The default differs per release and tmux only shows it once the option is unset. One command
  # line, so nothing is drawn before the value is back.
  case $now in *';') last="${now%;}\;" ;; *) last="$now" ;; esac
  default="$(ob_tmux set -gu "$1" ';' show -gv "$1" ';' set -g "$1" "$last" 2>/dev/null)"
  REPLY=user
  [ "$now" != "$default" ] || REPLY=default
}

# REPLY = the message-format. $1 = surface hex.
_pr_format() {
  local s="$1" on fg purple warn info raised width plain cmd label ask search block kind
  pal_resolve on_accent; on="$REPLY"
  pal_resolve fg; fg="$REPLY"
  pal_resolve purple; purple="$REPLY"
  pal_resolve warn; warn="$REPLY"
  pal_resolve info; info="$REPLY"
  pal_resolve surface_2; raised="$REPLY"

  # tmux 3.8 gives a prompt's format no client, and in a picker no window either: that reads as
  # narrow, so the block is plain there
  width='#{?#{client_width},#{client_width},#{window_width}}'
  plain="#{||:#{==:#{@onebar_icons},plain},#{e|<:$width,#{@onebar_tab_narrow_cols}}}"

  # tmux ends every prompt with a space, except the bare `:`. That is all a format can see.
  cmd='#{==:#{message},:}'
  ask='#{m/r:([(]./n[)]|^Kill .*[?]) $,#{message}}'
  search='#{m/r:^[(](search|filter),#{message}}'
  # `(rename-window) ` and `Join into window: ` without their punctuation, one space at the end
  label='#{?#{m/r:^[(][^()]*[)] $,#{message}},#{s/[()]//:message},#{s/[#:]* $//:message} }'

  # vi command mode hollows the block out: keys move about, they do not type
  block="#{?#{command_prompt},#[fg=$purple]#[bg=$raised],#[fg=$on]#[bg=$purple]}#[bold] "
  kind="#{?$cmd,$PR_I_CMD,#{?$search,$PR_I_SEARCH,$PR_I_INPUT}} "
  block="$block#{?$plain,,$kind}#{?$cmd,cmd ,$label}"

  # push-default: a #[default] inside a message goes back to the surface, not to the terminal
  s="#[nobold]#[fg=$fg]#[bg=$s]#[push-default] "
  ask="#{?$ask,#[fg=$on]#[bg=$warn]#[bold] #{?$plain,,$PR_I_ASK }confirm $s#{message},$block$s}"
  REPLY="#[fill=$1]#{?#{||:$cmd,#{m/r: $,#{message}}},$ask,"
  REPLY="$REPLY#[fg=$on]#[bg=$info]#[bold] #{?$plain,msg,$PR_I_MSG} $s#{message}}"
}

_pr_set() {
  rd_set "$1" "$2"
  rd_set "@onebar__last_$1" "$2"
}

# Queues the options, all of them or none: once the user has set one, or with @onebar_prompt_bar
# off, whatever onebar wrote before goes back to tmux's default.
pr_rebuild() {
  local opt own="" take=1 format=0 surface text dim
  [ "$(ob_opt @onebar_prompt_bar)" != off ] || take=0
  for opt in $PR_OPTS; do
    _pr_owner "$opt"
    case $REPLY in
      user) take=0 ;;
      ours) own="$own $opt" ;;
    esac
    [ "$opt" != message-format ] || [ "$REPLY" = none ] || format=1
  done
  if [ "$take" = 0 ]; then
    for opt in $own; do rd_unset "$opt"; done
    return 0
  fi
  pal_resolve surface_1; surface="$REPLY"
  pal_resolve fg_dim; dim="$REPLY"
  # without the block the text itself carries the hue
  if [ "$format" = 1 ]; then pal_resolve fg; else pal_resolve purple; fi
  text="$REPLY"
  _pr_set message-style "fg=$text,bg=$surface,fill=$surface"
  _pr_set message-command-style "fg=$dim,bg=$surface,fill=$surface"
  [ "$format" = 1 ] || return 0
  _pr_format "$surface"
  _pr_set message-format "$REPLY"
}
