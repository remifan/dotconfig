#!/bin/sh
# Keep Claude's state in the option @agent-state of its tmux pane: "asks", "done"
# or nothing. .tmux.conf shows it, and clears it once you visit the pane.
[ -n "$TMUX_PANE" ] || exit 0
exec </dev/null >/dev/null 2>&1
if [ -z "$1" ]; then
    tmux set-option -pu -t "$TMUX_PANE" @agent-state
elif ! tmux list-clients -F '#{pane_id} #{client_flags}' | grep -q "^$TMUX_PANE .*focused"; then
    tmux set-option -p -t "$TMUX_PANE" @agent-state "$1" # (You are not looking at it.)
fi
exit 0
