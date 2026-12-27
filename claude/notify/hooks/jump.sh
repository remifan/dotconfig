#!/bin/sh
# Go to a pane after a click: jump.sh <tty of the terminal clicked in> <pane>
# If another kitty tab or window on the same computer already shows its session, go
# there (needs allow_remote_control in kitty.conf). Otherwise switch this terminal to it.
tty=$1 pane=$2
exec </dev/null 2>/dev/null

other=$("${0%/*}/tab.sh" "$tty" "$pane")
if [ -n "$other" ]; then
    # (First its window, or the one it shows now would count as visited.)
    tmux select-window -t "$pane" \; select-pane -t "$pane"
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
