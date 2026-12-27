#!/bin/sh
# Go to a pane after a click: jump.sh <tty of the terminal clicked in> <pane>
# If another kitty tab or window on the same computer already shows its session, go
# there (needs allow_remote_control in kitty.conf). Otherwise switch this terminal to it.
tty=$1 pane=$2
exec </dev/null 2>/dev/null

# Where a client of tmux comes from, over SSH.
from() { tr '\0' '\n' <"/proc/$1/environ" | sed -n 's/^SSH_CONNECTION=\([^ ]*\).*/\1/p'; }

here=$(tmux list-clients -f "#{==:#{client_tty},$tty}" -F '#{client_pid}')
other=$(tmux list-clients -t "$(tmux display-message -p -t "$pane" '#{session_id}')" \
    -F "#{==:#{client_tty},$tty} #{client_activity} #{client_pid} #{client_tty} #{client_termname}" | sort -r |
    while read -r same _ pid client term; do
        [ "$same" = 0 ] || break # (it is shown right here)
        case $term in *kitty*) [ "$(from "$pid")" != "$(from "$here")" ] || { echo "$client"; break; } ;; esac
    done)

if [ -n "$other" ]; then
    printf '\033P@kitty-cmd{"cmd":"focus-window","version":[0,26,0],"no_response":true}\033\\' >"$other"
    # Is it in front now? If not, remote control is off, or its connection is dead.
    # (Ask before switching it: that also makes tmux count it as focused.)
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
        sleep 0.1
        [ -n "$(tmux list-clients -f "#{&&:#{==:#{client_tty},$other},#{m:*focused*,#{client_flags}}}")" ] || continue
        tty=$other
        break
    done
fi
tmux switch-client -c "$tty" -t "$pane"
