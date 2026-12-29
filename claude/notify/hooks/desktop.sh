#!/bin/sh
# One desktop notification from kitty for all agents that wait for you in tmux:
#   desktop.sh show <tty> <pane> <asks|broken|done> <title> <text> <always|unfocused>
#   desktop.sh hide <tty>
# It is updated in place, without a sound if one more agent has just finished. A click
# jumps to the first agent in the list. .tmux.conf removes it once you are back in the
# terminal.
id=tmux tty=$2
if [ "$1" = hide ]; then
    printf '\033]99;i=%s:p=close;\033\\' $id >"$tty"
    tmux set-option -gu @desktop-hide
    exit 0
fi
pane=$3 state=$4 title=$5 text=$6 when=$7 how=

# Those that need you come first, then the latest.
agents=$(tmux list-panes -a -f '#{@agent-state}' \
    -F '#{@agent-state} #{@agent-time} #{pane_id} #{session_name} · #{E:@agent-name}' | sort -k1,1 -k2,2nr)
if [ "$(echo "$agents" | wc -l)" -gt 1 ]; then
    pane=$(echo "$agents" | head -n 1 | cut -d ' ' -f 3)
    text=$(echo "$agents" | head -n 8 | sed 's/^asks [^ ]* [^ ]*/!/; s/^broken [^ ]* [^ ]*/✗/; s/^done [^ ]* [^ ]*/✓/')
    # "2 agents have finished", or "1 needs you, 1 failed, 2 finished".
    count() { echo "$agents" | grep -c "^$1 "; }
    title=$(echo "$(count asks) need you, $(count broken) failed, $(count done) finished" |
        sed 's/^0 [^,]*, //; s/^0 [^,]*, //; s/, 0 [^,]*//g; s/^1 need /1 needs /
            /,/!{ s/ / agents /; s/ f/ have f/; }')
    [ "$state" != done ] || [ -z "$(tmux show-options -gqv @desktop-hide)" ] || how=:s=c2lsZW50 # ("silent")
fi

# On a click, kitty sends back the id. That is a key for tmux.
tmux set-option -s 'user-keys[0]' "$(printf '\033]99;i=%s;\033\\' $id)" \; set-option -g @desktop-pane "$pane" \; \
    bind-key -n User0 run-shell -b "#{@jump} #{client_tty} '#{@desktop-pane}'" \; set-option -g @desktop-hide "'$0' hide $tty"
base64() { printf %s "$1" | command base64 | tr -d '\n'; }
printf '\033]99;i=%s:d=0:e=1:a=focus,report:o=%s%s;%s\033\\\033]99;i=%s:p=body:e=1;%s\033\\' \
    $id "$when" "$how" "$(base64 "$title")" $id "$(base64 "$text")" >"$tty"
