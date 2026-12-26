#!/bin/sh
# Draw a notification in the top right corner of a kitty that shows tmux:
#   bubble.sh show <tty> <columns> <cell width> <cell height> <pane> <style> <title> <text>
#   bubble.sh hide <tty> [<time it was shown>]
# It is a picture above the text, so it takes no keys. It starts in the first row,
# transparent over the status line, as pictures inside a pane scroll with its text.
# .tmux.conf handles the click and hides it early. Needs ImageMagick with Pango.
image=7755 columns=44 rows=3 seconds=8

tty=$2
if [ "$1" = hide ]; then
    [ -z "$3" ] || [ "$3" = "$(tmux show-options -gqv @bubble-time)" ] || exit 0
    printf '\033_Ga=d,d=I,i=%s,q=2\033\\' $image >"$tty"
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

w=$((columns * cw)) h=$((rows * ch)) file=$(mktemp) || exit 1
trap 'rm -f "$file"' EXIT
convert -size ${w}x$h xc:none -fill "$bg" -stroke "$fg" \
    -draw "stroke-opacity 0.35 roundrectangle 1,$((ch * 10 / 9)) $((w - cw / 2)),$((ch * 26 / 9)) $((ch / 4)),$((ch / 4))" \
    -background none -define pango:ellipsize=end -define pango:wrap=char -size $((w - 3 * cw))x$((ch * 9 / 10)) \
    \( "$(line $((ch * 58 / 100)) "$fg" bold "$8")" \) -geometry +$cw+$((ch * 128 / 100)) -composite \
    \( "$(line $((ch * 52 / 100)) '#c8c8c8' normal "$9")" \) -geometry +$cw+$((ch * 205 / 100)) -composite \
    -colors 48 PNG8:- | base64 | tr -d '\n' | fold -w 4096 >"$file"
[ -s "$file" ] || exit 1

now=$(date +%s%N) left=$((total - columns))
{
    printf '\a\0337\033[1;%sH' $((left + 1))
    control="a=T,f=100,i=$image,p=1,q=2,C=1,z=1,"
    while IFS= read -r chunk || [ -n "$chunk" ]; do
        printf '\033_G%sm=1;%s\033\\' "$control" "$chunk"
        control=
    done <"$file"
    printf '\033_Gm=0;\033\\\0338'
} | dd obs=1M 2>/dev/null >"$tty" # (One write, so that tmux's own output cannot get in between.)

hide="'$0' hide $tty"
tmux set-option -g @bubble "$pane" \; set-option -g @bubble-tty "$tty" \; set-option -g @bubble-left $left \; \
    set-option -g @bubble-time "$now" \; set-option -g @bubble-hide "$hide" \; run-shell -b -d $seconds "$hide $now"
