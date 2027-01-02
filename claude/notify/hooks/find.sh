#!/bin/sh
# Search all sessions and agents of tmux in a popup, and go to the one you choose:
#   find.sh <tty of the terminal you are in>
# A line for each agent, and for each window without one. The previous session comes
# first, then the ones before it, and last the one you are in. Below the list is the
# screen of the one selected. Both are live (find.py). Needs fzf 0.71 and Python 3.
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
    tmux list-panes -a -f "#{||:$agent,#{&&:#{pane_active},#{==:#{P:#{?$agent,x,}},}}}" -F "#{E:@recent}$tab\
#{window_active}$tab#{window_index}$tab#{pane_id}$tab#{p15:#{=14:session_name}:#{window_index}}$tab\
#{E:@recent-label}$tab#{E:@agent-label}#{p9:pane_current_command}$tab\
#{?$agent,#{E:@agent-name},#{b:pane_current_path}}" |
        awk '{ match($0, /^x*/); print (RLENGTH ? RLENGTH : 9999) substr($0, RLENGTH + 1) }' |
        sort -t "$tab" -k 1,1n -k 2,2nr -k 3,3n | cut -f 4- | colours
}

# The agents that wait for you, as they may be further down in the list.
waiting() {
    for state in "asks needs you" "broken failed" "done finished"; do
        windows=$(tmux list-panes -a -f "#{==:#{@agent-state},${state%% *}}" -F '#{session_name}:#{window_index}' | tr '\n' ' ')
        [ -z "$windows" ] || printf '#[%s] %s #[default] %s  ' \
            "$(tmux show-options -gv "@${state%% *}-style")" "${state#* }" "$windows"
    done | sed 's/$/#[fg=#7d8fa1]Tab: next/' | grep . || echo "#[fg=#7d8fa1]No agent is waiting for you"
}

case $1 in
list) # (for find.py)
    waiting | colours
    list
    ;;
next) # next <folder> <1 or -1> <pane> <panes in the list>: select the next one that waits. The first time, or if you
    # have moved since, that is the first of those that need you, then come those that failed, and those that finished.
    file=$2/next step=$3 pane=$4
    shift 4
    read -r last <"$file"
    tmux list-panes -a -f '#{@agent-state}' -F '#{@agent-state} #{@agent-time} #{pane_id}' | sort -k1,1 -k2,2nr |
        awk -v step="$step" -v pane="$pane" -v last="$last" -v list="$*" -v file="$file" '
            BEGIN { at = step < 0; for (i = split(list, panes, " "); i; i--) line[panes[i]] = i }
            $3 in line { waits[n++] = $3; if ($3 == pane && pane == last) at = n }
            END {
                if (!n) exit
                to = waits[(at - 1 + step + n) % n]
                if (to == pane) to = waits[(at - 1 + 2 * step + 2 * n) % n]
                print "pos(" line[to] ")"
                print to >file
            }'
    ;;
*)
    dir=$(mktemp -d) || exit 1
    trap 'rm -rf "$dir"' EXIT
    mkfifo "$dir/first"
    "$0" list | cat >"$dir/first" & # (while the popup starts)
    tmux display-popup -c "$1" -E -w 90% -h 80% -S 'fg=#3a6ea5' "python3 -S '${0%/*}/find.py' '$0' '$dir'"
    pane=$(cut -f 1 "$dir/choice")
    [ -z "$pane" ] || "${0%/*}/jump.sh" "$1" "$pane"
    ;;
esac
