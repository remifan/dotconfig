#!/bin/sh
# Which other kitty tab or window on the same computer shows the session of a pane?
#   tab.sh <tty of a terminal> <pane>
# Prints its tty; nothing if that terminal shows the session itself, or no other does.
tty=$1 pane=$2
exec </dev/null 2>/dev/null

# Where a client of tmux comes from, over SSH.
from() { tr '\0' '\n' <"/proc/$1/environ" | sed -n 's/^SSH_CONNECTION=\([^ ]*\).*/\1/p'; }

here=$(tmux list-clients -f "#{==:#{client_tty},$tty}" -F '#{client_pid}')
tmux list-clients -t "$(tmux display-message -p -t "$pane" '#{session_id}')" \
    -F "#{==:#{client_tty},$tty} #{client_activity} #{client_pid} #{client_tty} #{client_termname}" | sort -r |
    while read -r same _ pid client term; do
        [ "$same" = 0 ] || break
        case $term in *kitty*) [ "$(from "$pid")" != "$(from "$here")" ] || { echo "$client"; break; } ;; esac
    done
