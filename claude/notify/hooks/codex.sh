#!/bin/sh
# The same for Codex, called by its hooks.json: codex.sh [asks|done]
#
# Its hooks may run in a background server, outside tmux. So find the pane by the ID
# of the session, which is in the title (tui.terminal_title in config.toml, cut to 29
# characters). `codex exec` has no title: it does not notify.
state=$1 input=$(cat)
exec </dev/null >/dev/null 2>&1

id=$(printf %s "$input" | jq -r '.session_id[:29]')
case $id in '' | *[!0-9a-f-]*) exit 0 ;; esac
[ "$state" = asks ] && title="*Action Required*$id*" tries=30 || title="*$id*" tries=1

# (Codex may also approve by itself. It asks you once the title says so.)
while pane=$(tmux list-panes -a -f "#{m:$title,#{pane_title}}" -F '#{pane_id}' | head -n 1) && [ -z "$pane" ]; do
    tries=$((tries - 1))
    [ $tries -gt 0 ] || exit 0
    sleep 0.1
done

TMUX=$(tmux display-message -p '#{socket_path},#{pid},0') TMUX_PANE=$pane
export TMUX TMUX_PANE
printf %s "$input" | "${0%/*}/tmux-state.sh" $state
exit 0
