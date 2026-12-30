#!/bin/sh
# The same for Codex, called by its hooks.json: codex.sh [asks|done]
#
# Its hooks may run in a background server, outside tmux. So find the pane by the ID
# of the session, which is in the title (tui.terminal_title in config.toml, cut to 29
# characters). `codex exec` has no title: it does not notify.
#
# No hook runs when a turn fails, only the session's file says so. So each prompt starts
# "codex.sh watch <pane> <turn>" in tmux, which reads that until the turn is over.
state=$1
if [ "$state" = watch ]; then
    exec </dev/null >/dev/null 2>&1
    pane=$2 turn=$3 error=
    while sleep 2; do
        # Only while this is the last turn of a Codex that still runs.
        now=$(tmux display-message -p -t "$pane" '#{?pane_dead,,#{pane_current_command}} #{@codex-turn}')
        case $now in "codex $turn "*) ;; *) exit 0 ;; esac
        end=$(tail -n 40 "${now#"codex $turn "}" | grep -E '"type":"(task_complete|turn_aborted)"' | grep -F "$turn" | tail -n 1)
        [ -z "$end" ] || break
    done
    # (Some messages are JSON from the server.)
    input=$(printf %s "$end" | jq -c '.payload.error | select(.) |
        (.message? // "Codex has stopped with an error" | (fromjson? | .error.message?) // .) as $text |
        {hook_event_name: "StopFailure", last_assistant_message: $text}')
    [ -n "$input" ] || exit 0
    TMUX_PANE=$pane
    export TMUX_PANE
    printf %s "$input" | "${0%/*}/tmux-state.sh" broken
    exit 0
fi

input=$(cat)
exec </dev/null >/dev/null 2>&1

id=$(printf %s "$input" | jq -r '.session_id[:29]')
case $id in '' | *[!0-9a-f-]*) exit 0 ;; esac
# (Codex may also approve by itself. It asks you once the title says so. And a new
# session has its title only after the first prompt.)
title="*$id*" tries=30
case $state in asks) title="*Action Required*$id*" ;; done) tries=1 ;; esac
while pane=$(tmux list-panes -a -f "#{m:$title,#{pane_title}}" -F '#{pane_id}' | head -n 1) && [ -z "$pane" ]; do
    tries=$((tries - 1))
    [ $tries -gt 0 ] || exit 0
    sleep 0.1
done

TMUX=$(tmux display-message -p '#{socket_path},#{pid},0') TMUX_PANE=$pane
export TMUX TMUX_PANE
printf %s "$input" | "${0%/*}/tmux-state.sh" $state

if [ -z "$state" ]; then
    turn=$(printf %s "$input" | jq -r '.turn_id // empty') file=$(printf %s "$input" | jq -r '.transcript_path // empty')
    case $turn in '' | *[!0-9a-f-]*) exit 0 ;; esac
    [ -z "$file" ] || tmux set-option -p -t "$pane" @codex-turn "$turn $file" \; run-shell -b "'$0' watch $pane $turn"
fi
exit 0
