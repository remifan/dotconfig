# Local floating reference for the mappings in kitty.conf. Run with zsh -f.
emulate -L zsh
typeset blue=$'\e[1;38;2;127;203;255m' mint=$'\e[1;38;2;114;232;193m'
typeset white=$'\e[1;38;2;243;248;255m' soft=$'\e[38;2;157;178;202m' normal=$'\e[0m'

pair() {
    printf '   %s%-15s%s%-20s%s%-14s%s%s\n' "$blue" "$1" "$normal" "$2" "$blue" "$3" "$normal" "$4"
}
heading() {
    printf '\n   %s%-35s%s%s\n' "$mint" "$1" "$2" "$normal"
}

printf '\e[?25l\e[2J\e[H\n   %sKitty shortcuts%s                       %sEsc  /  q  /  Cmd+/  to close%s\n' "$white" "$normal" "$soft" "$normal"
printf '\n   %s⌘D%s  %sKitty’s prefix%s                 %s⌘D → D%s  Bottom dock\n' "$blue" "$normal" "$white" "$normal" "$blue" "$normal"
printf '   %sPress ⌘D, release both keys, then press the shortcut below.%s\n' "$soft" "$normal"
heading 'DOCK A SHELL' 'SPLIT & ZOOM'
pair 'D' 'Bottom of tab' 'V' 'Split right'
pair 'W' 'Right of pane' 'S' 'Split below'
pair 'A' 'Left in all tabs' 'Z' 'Toggle zoom'
heading 'FOCUS & MOVE' 'DIRECTIONS'
pair 'Space' 'Previous pane' 'H / L' 'Left / right'
pair 'H/J/K/L' 'Focus pane or dock' 'J / K' 'Down / up'
pair 'Shift+H/J/K/L' 'Move pane' '' ''
heading 'WORKSPACES' 'MANAGED SSH TABS'
pair 'O' 'Open workspace' 'R' 'Retry dropped hosts'
pair 'P' 'Save window' 'X' 'Close workspace'
printf '\n   %sDirect shortcuts%s   %sNo prefix needed%s\n' "$white" "$normal" "$soft" "$normal"
heading 'PANES & DOCKS' 'TABS'
pair 'Cmd+Opt+Arrow' 'Focus neighbor' 'Cmd+T' 'New tab'
pair 'Cmd+R' 'Resize' 'Cmd+Shift+[' 'Previous tab'
pair 'Cmd+Shift+D' 'Close pane or dock' 'Cmd+Shift+]' 'Next tab'
pair 'Cmd+Enter' 'New pane' 'Cmd+W' 'Close tab'
pair 'Cmd+Shift+R' 'Stop mouse codes' '' ''
while read -rsk1 key; do
    [[ $key == $'\e' || $key == [qQ] ]] && break
done
