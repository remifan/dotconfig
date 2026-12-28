#!/bin/sh
# Claude needs you ("asks") or has finished ("done"): send a notification. Needs jq.
# (codex.sh calls this for Codex.)
#
# In tmux it also marks the pane, which .tmux.conf shows until you visit it. The
# notification then comes from every session, also if no terminal is attached to it:
# a bubble in kitty (bubble.sh) and, unless you are in kitty, one desktop notification
# for all agents (desktop.sh). A click on either jumps to the agent. Without an
# argument: remove the mark.
state=$1 input=

# A background session doesn't know its pane: it is the one it was sent to the background
# from, or that has it open with "claude attach". (Linux only, as this needs /proc.)
if [ -z "$TMUX_PANE" ] && [ -d /proc/self ]; then
    input=$(cat)
    set -- $(cat "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/sessions/*.json 2>/dev/null |
        jq -rs --arg id "$(printf %s "$input" | jq -r .session_id)" \
            '(map(select(.sessionId == $id))[0].jobId // empty) as $job |
            $job, (.[] | select(.parkedJobId == $job).pid)' 2>/dev/null)
    job=$1
    for pid in ${job:+$(pgrep -f "claude attach $job")} "$@"; do
        [ "$pid" != "$job" ] && [ -r "/proc/$pid/environ" ] || continue
        eval "$(tr '\0' '\n' <"/proc/$pid/environ" | sed -n "s/^\(TMUX\|TMUX_PANE\)=\([%/a-zA-Z0-9_,.-]*\)$/export \1='\2'/p")"
        [ -z "$TMUX_PANE" ] || break
    done
fi

if [ -z "$state" ]; then
    [ -z "$TMUX_PANE" ] || tmux set-option -pu -t "$TMUX_PANE" @agent-state \; \
        if-shell -F '#{@button}' 'run-shell -b "#{@button}"' </dev/null >/dev/null 2>&1
    exit 0
fi

# The title for outside tmux, and the text.
[ -n "$input" ] || input=$(cat)
input=$(printf %s "$input" | jq -r '
    def clean: gsub("[*`#;]|[[:cntrl:]]+"; " ") | gsub(" +"; " ") | ltrimstr(" ") | .[:160];
    "Claude · \(.cwd // "" | split("/") | last // "" | clean)",
    (if .hook_event_name == "Stop" then .last_assistant_message // "" | if . == "" then "Finished" else . end
    elif .hook_event_name == "PermissionRequest" then
        "Needs permission: \(.tool_name // "tool") \(.tool_input | .description? // .command? // .file_path? // "")"
    else .message // .tool_input.questions[0].question? // "Needs your input" end | clean)')
title=${input%%
*} text=${input#*
}

if [ -z "$TMUX_PANE" ]; then
    jq -nc --arg title "$title" --arg text "$text" '{terminalSequence: "\u0007\u001b]777;notify;\($title);\($text)\u0007"}'
    exit 0
fi

exec </dev/null >/dev/null 2>&1

# The terminal you are in, or else the one you used last. Focused is 2: yes, 0: no, or
# 1: maybe, as tmux says yes for a new terminal until it hears from it, which a tab
# opened in the background never does.
set -- $(tmux list-clients -f '#{client_tty}' -F "#{?#{m:*focused*,#{client_flags}},\
#{?#{e|>:#{client_activity},#{client_created}},2,1},0} #{client_activity} #{pane_id} \
#{client_termname} #{client_tty} #{client_width} #{client_cell_width} #{client_cell_height}" | sort -r | head -n 1)
focused=$1 shown=$3 term=$4 tty=$5
if [ "$focused $shown" = "2 $TMUX_PANE" ]; then
    printf '\a' >"$tty" # You are looking at it.
    exit 0
fi
# (With a bubble, the label in the corner waits until that is gone.)
bubble=
case $term in *kitty*) [ "$shown" = "$TMUX_PANE" ] || bubble=$TMUX_PANE ;; esac
[ -z "$bubble" ] || tmux set-option -g @bubble-tty "$tty" \; set-option -g @bubble "$bubble"
tmux set-option -p -t "$TMUX_PANE" @agent-state "$state" \; set-option -p -t "$TMUX_PANE" @agent-time "$(date +%s)" \; \
    set-option -p -t "$TMUX_PANE" @agent-text "$text" \; \
    set-option -goq @agent-name '#{s/^[^ -~] //:pane_title}' \; \
    set-option -g @jump "'${0%/*}/jump.sh'" \; set-option -g @agent-menu "'${0%/*}/menu.sh'" \; \
    set-option -g @button "'${0%/*}/button.sh'" \; run-shell -b "#{@button}" # (what clicks and hooks run)
[ -n "$tty" ] || exit 0

title=$(tmux display-message -p -t "$TMUX_PANE" '#{session_name} · #{E:@agent-name}')
case $term in
*kitty*)
    # Ring in the tab that shows the agent: kitty marks that one with a bell.
    tab=$("${0%/*}/tab.sh" "$tty" "$TMUX_PANE")
    printf '\a' >"${tab:-$tty}"
    style=$(tmux show-options -gqv "@$state-style")
    # You may see kitty without being in it, so the bubble comes in any case. The desktop
    # notification is left to kitty, which knows for sure whether you are in this tab.
    when=unfocused
    [ -z "$bubble" ] || "${0%/*}/bubble.sh" show "$tty" "$6" "$7" "$8" "$TMUX_PANE" \
        "${style:-fg=#cccccc,bg=#3a3a3a}" "$title" "$text" || {
        when=always
        tmux set-option -gu @bubble \; run-shell -b "#{@button}"
    }
    [ "$focused $when" = "2 unfocused" ] ||
        "${0%/*}/desktop.sh" show "$tty" "$TMUX_PANE" "$state" "$title" "$text" $when
    ;;
*)
    printf '\a\033]777;notify;%s;%s\a' "$(printf %s "$title" | tr ';' ' ')" "$text" >"$tty"
    ;;
esac
exit 0
