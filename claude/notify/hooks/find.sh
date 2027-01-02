#!/bin/sh
# Search all sessions and agents of tmux in a popup, and go to the one you choose:
#   find.sh <tty of the terminal you are in>
# A line for each agent, and for each window without one. The previous session comes
# first, then the ones before it, and last the one you are in. Both the list and the
# preview are live. Needs fzf 0.71, and curl for the live list. (It uses formats from .tmux.conf.)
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
pick) # (in the popup)
    list >"$2/list"
    waiting | colours >"$2/waiting"
    command -v curl >/dev/null && "$0" watch "$2" >/dev/null &
    fzf --ansi --delimiter='\t' --with-nth=2.. --nth=1,3.. --tabstop=1 --tiebreak=index --no-multi \
        --layout=reverse --info=inline-right --prompt='Go to: ' --header="$(cat "$2/waiting")" --preview="'$0' preview {1} '$2'" \
        --preview-window=down,50%,follow,noinfo,border-top --no-scrollbar --highlight-line --bind=left-click:accept \
        --listen="$2/fzf.sock" --id-nth=1 --bind=load:untrack-current \
        --bind="tab:transform('$0' next '$2' 1 {1} {*1})" --bind="shift-tab:transform('$0' next '$2' -1 {1} {*1})" \
        --bind="preview-scroll-up,shift-up:execute-silent('$0' scroll '$2' {1} 1)" \
        --bind="preview-scroll-down,shift-down:execute-silent('$0' scroll '$2' {1} -1)" \
        --color='fg+:#ffffff,bg+:#1f3347,gutter:#0b121c,hl:#3fcfff,hl+:#3fcfff,pointer:#3fcfff,prompt:#3fcfff,border:#3a6ea5,spinner:#0b121c' \
        <"$2/list" >"$2/choice"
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
preview) # Show the screen again whenever it changes, until fzf stops this. As fzf then goes back to
    # the end each time, scrolling is done here: by leaving out the last lines.
    up=0
    while [ -d "$3" ]; do
        read -r pane lines <"$3/scroll" && [ "$pane" = "$2" ] && up=$lines
        screen=$(tmux capture-pane -ep -t "$2" | awk -v pane="$2" -v up="$up" -v rows="$FZF_PREVIEW_LINES" -v file="$3/scroll" '
            { line[NR] = $0 }
            /[^ ]/ { end = NR }
            END {
                most = end > rows ? end - rows : 0
                if (up > most) print pane, up = most >file
                for (i = 1; i < end - up; i++) print line[i]
                printf "%s\033[m", line[end - up] # (keeps empty lines before it, too)
            }')
        [ "$screen" = "$last" ] || printf '\033[2J%s\n' "$screen"
        last=$screen
        sleep 0.1
    done
    ;;
scroll) # scroll <folder> <pane> <lines>
    read -r pane up <"$2/scroll" && [ "$pane" = "$3" ] || up=0
    up=$((up + $4))
    [ $up -ge 0 ] || up=0
    echo "$3 $up" >"$2/scroll"
    ;;
watch) # When something changes, such as an agent that has finished, let fzf load the list again. The selected line stays.
    fzf() { curl -s -m 2 --unix-socket "$dir/fzf.sock" "http://fzf/$@"; }
    dir=$2
    while sleep 0.5 && [ -d "$dir" ]; do
        list >"$dir/list.new"
        waiting | colours >"$dir/waiting.new"
        cmp -s "$dir/list.new" "$dir/list" && cmp -s "$dir/waiting.new" "$dir/waiting" && continue
        # (Not while you type, as it ignores keys for a moment.)
        while state=$(fzf '?limit=0') && [ "$state" != "$before" ]; do
            before=$state
            sleep 0.3
        done
        mv "$dir/list.new" "$dir/list"
        mv "$dir/waiting.new" "$dir/waiting"
        fzf "" -d "transform-header(cat '$dir/waiting')+track-current+reload-sync(cat '$dir/list')" || rm "$dir/waiting" # (try again)
    done
    ;;
*)
    dir=$(mktemp -d) || exit 1
    trap 'rm -rf "$dir"' EXIT
    tmux display-popup -c "$1" -E -w 90% -h 80% -S 'fg=#3a6ea5' "'$0' pick '$dir'"
    pane=$(cut -f 1 "$dir/choice")
    [ -z "$pane" ] || "${0%/*}/jump.sh" "$1" "$pane"
    ;;
esac
