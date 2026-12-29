#!/bin/sh
# Search all sessions and agents of tmux in a popup, and go to the one you choose:
#   find.sh <tty of the terminal you are in>
# A line for each agent, and for each window without one. The previous session comes
# first, then the ones before it, and last the one you are in. Needs fzf.
# (It uses formats from .tmux.conf.)
exec 2>/dev/null
tab=$(printf '\t')

# tmux writes colours as "#[fg=#d5e3f0 bg=#2c537d bold]"; fzf wants escape codes.
colours() {
    awk '
        function hex(s,  i, n) {
            for (i = 1; i <= 2; i++) n = n * 16 + index("0123456789abcdef", tolower(substr(s, i, 1))) - 1
            return n
        }
        function code(s) {
            if (s == "bold") return ";1"
            if (s !~ /^[fb]g=#/) return ""
            return (s ~ /^f/ ? ";38" : ";48") ";2;" hex(substr(s, 5, 2)) ";" hex(substr(s, 7, 2)) ";" hex(substr(s, 9, 2))
        }
        {
            while (match($0, /#\[[^]]*\]/)) {
                n = split(substr($0, RSTART + 2, RLENGTH - 3), part, /[ ,]/)
                codes = ""
                for (i = 1; i <= n; i++) codes = codes code(part[i])
                $0 = substr($0, 1, RSTART - 1) "\033[0" codes "m" substr($0, RSTART + RLENGTH)
            }
            print
        }'
}

list() {
    agent='#{m/r:#{@agents},#{pane_current_command}}'
    tmux list-panes -a -f "#{||:$agent,#{&&:#{pane_active},#{==:#{E:@window-agents},}}}" -F "#{E:@recent}$tab\
#{window_active}$tab#{window_index}$tab#{pane_id}$tab#{p15:#{=14:session_name}:#{window_index}}$tab\
#{E:@recent-label}$tab#{?#{==:#{@agent-state},asks},#[#{@asks-style}]needs you#[default],\
#{?#{==:#{@agent-state},done},#[#{@done-style}]finished#[default] ,         }}$tab#{p9:pane_current_command}$tab\
#{?$agent,#{E:@agent-name},#{b:pane_current_path}}" |
        awk '{ match($0, /^x*/); print (RLENGTH ? RLENGTH : 9999) substr($0, RLENGTH + 1) }' |
        sort -t "$tab" -k 1,1n -k 2,2nr -k 3,3n | cut -f 4- | colours
}

# The agents that wait for you, as they may be further down in the list.
waiting() {
    for state in "asks needs you" "done finished"; do
        windows=$(tmux list-panes -a -f "#{==:#{@agent-state},${state%% *}}" -F '#{session_name}:#{window_index}' | tr '\n' ' ')
        [ -z "$windows" ] || printf '#[%s] %s #[default] %s  ' \
            "$(tmux show-options -gv "@${state%% *}-style")" "${state#* }" "$windows"
    done | grep . || echo "#[fg=#7d8fa1]No agent is waiting for you"
}

case $1 in
pick) # (in the popup)
    list | fzf --ansi --delimiter='\t' --with-nth=2.. --nth=1,3.. --tabstop=1 --tiebreak=index --no-multi \
        --layout=reverse --info=inline-right --prompt='Go to: ' --header="$(waiting | colours)" --preview="'$0' preview {1}" \
        --preview-window=down,50%,follow,noinfo,border-top --no-scrollbar --highlight-line --bind=left-click:accept \
        --color='fg+:#ffffff,bg+:#1f3347,gutter:#0b121c,hl:#3fcfff,hl+:#3fcfff,pointer:#3fcfff,prompt:#3fcfff,border:#3a6ea5' >"$2"
    ;;
preview) # (without the empty lines at the end)
    tmux capture-pane -ep -t "$2" | awk '/[^ ]/ { for (; n; n--) print ""; print; next } { n++ }'
    ;;
*)
    file=$(mktemp) || exit 1
    trap 'rm -f "$file"' EXIT
    tmux display-popup -c "$1" -E -w 90% -h 80% -S 'fg=#3a6ea5' "'$0' pick '$file'"
    pane=$(cut -f 1 "$file")
    [ -z "$pane" ] || "${0%/*}/jump.sh" "$1" "$pane"
    ;;
esac
