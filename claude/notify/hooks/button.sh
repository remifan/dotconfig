#!/bin/sh
# Draw the labels in the corner ("infra:1", "+2") like small bubbles, in every kitty that
# shows them. These are pictures above tmux's own text, which keeps the room for them,
# takes the clicks, and is what you see in other terminals. .tmux.conf runs this whenever
# the labels may have changed.
exec </dev/null 2>/dev/null
set -f # (A name may contain a *.)
. "${0%/*}/picture.sh"
first=7756 tint=58

# One at a time, or an older picture could come last.
[ -z "$TMUX" ] || ! command -v flock >/dev/null || { exec 9<"$(dirname "${TMUX%%,*}")" && flock -w 10 9; }
dir=$(mktemp -d) || exit 1
trap 'rm -rf "$dir"' EXIT
trap 'exit 1' HUP TERM

# A line for each label, from the right:
#   <tty> <since when> <cell width> <cell height> <number> <column> <columns> <style> <text>
# (@labels has "#[<style>]#[range=...] <text> #[norange]#[default] ." for each.)
labels() {
    tmux list-clients -f '#{m:*kitty*,#{client_termname}}' -F "#{client_tty} #{client_created} #{client_width} \
#{client_cell_width} #{client_cell_height} #{E:@labels}" |
        sed 's/#\[\([^]]*\)\]#\[range=[^]]*\] \([^.]*\) #\[norange\]#\[default\] [.]/\1 \2./g' |
        while read -r tty since column cw ch rest; do
            [ "$cw" -gt 0 ] && [ "$ch" -gt 0 ] || continue
            n=0
            while [ -n "$rest" ]; do
                rest=${rest%.}
                label=${rest##*.}
                rest=${rest%"$label"}
                # (A space before and after the text, and one after the label.)
                columns=$(($(printf %s "${label#* }" | LC_ALL=C.UTF-8 wc -L) + 2))
                column=$((column - columns - 1))
                echo "$tty $since $cw $ch $n $column $columns $label"
                n=$((n + 1))
            done
        done
}

# A file for each. (Without its text, that can be anything.)
name() { echo "$1" | cksum | tr ' ' -; }

# draw <cell width> <cell height> <number> <column> <columns> <style> <text>
draw() {
    cw=$1 ch=$2 n=$3 column=$4 w=$(($5 * $1)) style=$6
    shift 6
    fg=${style#*fg=} bg=${style#*bg=}
    fg=${fg%%,*} bg=${bg%%,*} file=$(mktemp "$dir/XXXXXX")
    box ${w}x$ch 0 0 $((w - 1)) $((ch - 1)) -background none -gravity center \
        \( +size "$(line $((ch * 65 / 100)) "$fg" bold "$*")" \) -geometry +0+0 -composite
    show $((first + n)) $((column + 1)) 0 $((w / 3)) 12 3000
}

# Again until nothing has changed meanwhile.
for _ in 1 2 3 4 5; do
    wanted=$(labels)
    shown=$(tmux show-options -gqv @button-shown)
    [ "$wanted" != "$shown" ] || break

    # Remove those that are gone, where the terminal is still there.
    clients=$(tmux list-clients -F '#{client_tty} #{client_created} ')
    echo "$shown" | while read -r tty since _ _ n _; do
        case $clients in *"$tty $since "*) ;; *) continue ;; esac
        echo "$wanted" | grep -q "^$tty $since [0-9]* [0-9]* $n " || hide $((first + n)) >"$tty" 9<&- &
    done

    # Draw the new ones, all at once, each only once for all terminals, then send them.
    new=$(echo "$wanted" | grep -vxF -e "$shown")
    echo "$new" | cut -d ' ' -f 3- | sort -u | {
        while read -r label; do
            [ -z "$label" ] || draw $label 9<&- >"$dir/$(name "$label")" &
        done
        wait
    }
    echo "$new" | while read -r tty _ label; do
        # (A dead connection must not hold up the others.)
        [ -z "$label" ] || printf %s "$(cat "$dir/$(name "$label")")" | send "$tty" 9<&- &
    done
    tmux set-option -g @button-shown "$wanted"
done
