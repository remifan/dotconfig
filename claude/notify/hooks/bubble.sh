#!/bin/sh
# Draw a notification in the top right corner of a kitty that shows tmux:
#   bubble.sh show <tty> <columns> <cell width> <cell height> <pane> <style> <title> <text>
#   bubble.sh hide <tty> [<time it was shown>]
# It is a picture above the text, so it takes no keys. It starts in the first row,
# transparent over the status line, as pictures inside a pane scroll with its text.
# .tmux.conf handles the click and hides it early, or else it stays for 15 seconds (or
# @bubble-seconds). Needs ImageMagick with Pango.
image=7755 columns=44 rows=3 tint=70
. "${0%/*}/picture.sh"

tty=$2
if [ "$1" = hide ]; then
    [ -z "$3" ] || [ "$3" = "$(tmux show-options -gqv @bubble-time)" ] || exit 0
    hide $image >"$tty"
    tmux set-option -gu @bubble
    exit 0
fi

total=$3 cw=$4 ch=$5 pane=$6 style=$7
[ "$total" -ge $((columns * 2)) ] && [ "$cw" -gt 0 ] && [ "$ch" -gt 0 ] || exit 1
fg=${style#*fg=} bg=${style#*bg=}
fg=${fg%%,*} bg=${bg%%,*}

# <size in pixels> <colour> <weight> <text>. (ImageMagick itself expands %, \ and &.)
line() {
    printf "pango:<span font='Sans %spx' foreground='%s' weight='%s'>%s</span>" "$1" "$2" "$3" \
        "$(printf %s "$4" | sed 's/&/\&amp;amp;/g; s/</\&amp;lt;/g; s/>/\&amp;gt;/g; s/\\/\\\\/g; s/%/%%/g')"
}

# (The box starts a bit below the status line.)
w=$((columns * cw)) top=$((ch * 10 / 9)) left=$((total - columns)) now=$(date +%s%N)
box ${w}x$((rows * ch)) 1 $top $((w - cw / 2 - 1)) $((ch * 26 / 9 - top)) \
    -background none -define pango:ellipsize=end -define pango:wrap=char -size $((w - 3 * cw))x$((ch * 9 / 10)) \
    \( "$(line $((ch * 65 / 100)) "$fg" bold "$8")" \) -geometry +$cw+$((ch * 121 / 100)) -composite \
    \( "$(line $((ch * 58 / 100)) '#c8c8c8' normal "$9")" \) -geometry +$cw+$((ch * 200 / 100)) -composite
show $image $((left + 1)) 1 $((box_w / 6)) 20 1600 | send "$tty"

hide="'$0' hide $tty" seconds=$(tmux show-options -gqv @bubble-seconds)
tmux set-option -g @bubble "$pane" \; set-option -g @bubble-tty "$tty" \; set-option -g @bubble-left $left \; \
    set-option -g @bubble-time "$now" \; set-option -g @bubble-hide "$hide" \; run-shell -b -d ${seconds:-15} "$hide $now"
