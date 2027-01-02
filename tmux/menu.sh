#!/bin/sh
# A menu of all agents that wait for you, in tmux: menu.sh <tty>
# Those that need you come first, then those that failed, then the latest. Choose one to jump to it.
tty=$1
exec </dev/null 2>/dev/null

width=$(($(tmux display-message -p -c "$tty" '#{client_width}') - 20))
[ $width -lt 100 ] || width=100
# (tmux expands the lines of a menu again, so no # from a name may get into them.)
agents=$(tmux list-panes -a -f '#{@agent-state}' -F "#{@agent-state} #{@agent-time} #{pane_id} \
#{=/$width/…:#{s/[#]//:session_name} · #{=/40/…:#{s/[#]//:#{E:@agent-name}}}  #[dim]#{s/[#]//:@agent-text}}" |
    sort -k1,1 -k2,2nr | head -n 15)
[ -n "$agents" ] || exit 0

group='' n=0
set --
while read -r state _ pane line; do
    if [ "$state" != "$group" ]; then
        group=$state heading="needs you"
        case $state in broken) heading=failed ;; done) heading=finished ;; esac
        set -- "$@" "-#[#{@$state-style}] $heading " "" ""
    fi
    n=$((n + 1)) key=$n
    [ $n -lt 10 ] || key=
    set -- "$@" "$line" "$key" "run-shell -b \"#{@jump} $tty '$pane'\""
done <<E
$agents
E
tmux if-shell -F "#{&&:#{@bubble},#{==:#{@bubble-tty},$tty}}" 'run-shell "#{@bubble-hide}"' # (it would cover the menu)
tmux display-menu -MO -c "$tty" -x R -y S -H "fg=#ffffff,bg=#3a3a3a" -- "$@" || exit 0
