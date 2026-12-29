#!/bin/sh
# Go to a pane, after a click or a key: jump.sh <tty of the terminal you are in> [<pane>]
# Without a pane: to the next agent that waits, first those that need you, then those that failed, then the latest.
# If another kitty tab or window on the same computer already shows its session, go
# there (needs allow_remote_control in kitty.conf). Otherwise switch this terminal to it.
tty=$1 pane=$2
exec </dev/null 2>/dev/null

if [ -z "$pane" ]; then
    here=$(tmux display-message -p -c "$tty" '#{pane_id}')
    pane=$(tmux list-panes -a -f "#{&&:#{@agent-state},#{!=:#{pane_id},$here}}" \
        -F '#{@agent-state} #{@agent-time} #{pane_id}' | sort -k1,1 -k2,2nr | head -n 1 | cut -d ' ' -f 3)
    if [ -z "$pane" ]; then
        tmux display-message -c "$tty" "No agent is waiting for you"
        exit 0
    fi
fi

other=$("${0%/*}/tab.sh" "$tty" "$pane")
if [ -n "$other" ]; then
    # (First its window, or the one it shows now would count as visited.)
    tmux select-window -t "$pane" \; select-pane -t "$pane"
    for try in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
        # Ask again now and then, as a request can get lost.
        case $try in 1 | 6 | 11)
            printf '\033P@kitty-cmd{"cmd":"focus-window","version":[0,26,0],"no_response":true}\033\\' >"$other" &
            ;;
        esac
        sleep 0.1
        # Is it in front now, instead of this one? (tmux counts one that was never in front as focused, too.)
        focused=" $(tmux list-clients -f '#{m:*focused*,#{client_flags}}' -F '#{client_tty}' | tr '\n' ' ')"
        case $focused in *" $tty "*) ;; *" $other "*) exit 0 ;; esac
    done
    case $focused in *" $tty "*) ;; *) exit 0 ;; esac # (You went elsewhere meanwhile.)
    # Remote control is off, or its connection is dead. Don't take over this terminal unasked.
    tmux if-shell -F "#{&&:#{@bubble},#{==:#{@bubble-tty},$tty}}" 'run-shell "#{@bubble-hide}"' # (it would cover the menu)
    tmux display-menu -MO -c "$tty" -x R -y S -T " #{s/[#]//:session_name} is in another tab, which doesn't answer " -t "$pane" -- \
        "Stay here" "" "" "Open it in this tab too" "" "switch-client -c '$tty' -t '$pane'"
    exit 0
fi
tmux switch-client -c "$tty" -t "$pane"
