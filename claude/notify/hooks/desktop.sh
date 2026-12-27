#!/bin/sh
# One desktop notification from kitty for all agents that wait for you in tmux:
#   desktop.sh show <tty> <pane> <asks|done> <title> <text>
#   desktop.sh hide <tty>
# It is updated in place, quietly if one more agent has just finished. A click jumps to
# the first agent in the list. .tmux.conf removes it once you are back in the terminal.
id=tmux tty=$2
if [ "$1" = hide ]; then
    printf '\033]99;i=%s:p=close;\033\\' $id >"$tty"
    tmux set-option -gu @desktop-hide
    exit 0
fi
pane=$3 state=$4 title=$5 text=$6 how=

# Those that need you come first, then the latest.
agents=$(tmux list-panes -a -f '#{@agent-state}' \
    -F '#{@agent-state} #{@agent-time} #{pane_id} #{session_name} · #{s/^[^ -~] //:pane_title}' | sort -k1,1 -k2,2nr)
asks=$(echo "$agents" | grep -c '^asks ') finished=$(echo "$agents" | grep -c '^done ')
if [ $((asks + finished)) -gt 1 ]; then
    pane=$(echo "$agents" | head -n 1 | cut -d ' ' -f 3)
    text=$(echo "$agents" | head -n 8 | sed 's/^asks [^ ]* [^ ]*/!/; s/^done [^ ]* [^ ]*/✓/')
    title="$asks need you, $finished finished"
    [ "$asks" != 1 ] || title="1 needs you, $finished finished"
    [ "$finished" != 0 ] || title="$asks agents need you"
    [ "$asks" != 0 ] || title="$finished agents have finished"
    [ "$state" = asks ] || [ -z "$(tmux show-options -gqv @desktop-hide)" ] || how=:u=0:s=c2lsZW50 # ("silent")
fi

# On a click, kitty sends back the id. That is a key for tmux.
tmux set-option -s 'user-keys[0]' "$(printf '\033]99;i=%s;\033\\' $id)" \; set-option -g @desktop-pane "$pane" \; \
    bind-key -n User0 run-shell -b "#{@jump} #{client_tty} '#{@desktop-pane}'" \; set-option -g @desktop-hide "'$0' hide $tty"
base64() { printf %s "$1" | command base64 | tr -d '\n'; }
[ -n "$how" ] || printf '\a' >"$tty"
printf '\033]99;i=%s:d=0:e=1:a=focus,report%s;%s\033\\\033]99;i=%s:p=body:e=1;%s\033\\' \
    $id "$how" "$(base64 "$title")" $id "$(base64 "$text")" >"$tty"
