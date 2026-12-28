# Pictures in kitty, for bubble.sh and button.sh, which read this file: a box in the
# colour $bg, tinted with $fg towards the right (up to the opacity $tint, in hex), and a
# band of light that sweeps over it, an animation that kitty plays by itself. Needs
# ImageMagick.

file=
png() { convert "$@" -define png:exclude-chunks=all PNG32:- | base64 | tr -d '\n'; }

# line <size in pixels> <colour> <weight> <text>: text for box. (ImageMagick itself expands %, \ and &.)
line() {
    printf "pango:<span font='Sans %spx' foreground='%s' weight='%s'>%s</span>" "$1" "$2" "$3" \
        "$(printf %s "$4" | sed 's/&/\&amp;amp;/g; s/</\&amp;lt;/g; s/>/\&amp;gt;/g; s/\\/\\\\/g; s/%/%%/g')"
}

# box <picture size> <x> <y> <width> <height> [<more for ImageMagick>]
# Draw it into $file, or a temporary one.
box() {
    if [ -z "$file" ]; then
        file=$(mktemp) || exit 1
        trap 'rm -f "$file"' EXIT
    fi
    size=$1 x=$2 y=$3 box_w=$4 box_h=$5
    shift 5
    png -size "$size" xc:none -fill "$bg" -draw "rectangle $x,$y $box_w,$((y + box_h))" \
        \( -size ${box_h}x$box_w gradient:"${fg}00"-"$fg$tint" -rotate -90 \) -geometry +$x+$y -composite \
        -fill none -stroke "$fg" -draw "stroke-opacity 0.35 rectangle $x,$y $box_w,$((y + box_h))" -stroke none "$@" |
        fold -w 4096 >"$file"
    [ -s "$file" ] || exit 1
}

# show <image id> <column> <z> <width of the band> <frames> <pause in ms>
# Print the codes that show the box in the first row.
show() {
    light=$(png \( -size ${box_h}x$(($4 / 2)) gradient:"${fg}00"-"${fg}58" \) \( +clone -flip \) -append -rotate -90)
    printf '\0337\033[1;%sH' "$2"
    control="a=T,f=100,i=$1,p=1,q=2,C=1,z=$3,"
    while IFS= read -r chunk || [ -n "$chunk" ]; do
        printf '\033_G%sm=1;%s\033\\' "$control" "$chunk"
        control=
    done <"$file"
    printf '\033_Gm=0;\033\\\0338'
    # Each frame is the picture with the band in another place (40 ms each), from
    # the second on; the first, the picture alone, stays for the pause.
    step=0
    while [ $step -lt "$5" ]; do
        printf '\033_Ga=f,f=100,i=%s,q=2,c=1,z=40,x=%s,y=%s;%s\033\\' "$1" \
            $((x + (box_w - $4) * step / ($5 - 1))) "$y" "$light"
        step=$((step + 1))
    done
    printf '\033_Ga=a,i=%s,q=2,r=1,z=%s,c=2,s=3,v=1\033\\' "$1" "$6"
}

# hide <image id>
hide() { printf '\033_Ga=d,d=I,i=%s,q=2\033\\' "$1"; }

# In one write, so that tmux's own output cannot get in between.
send() { dd obs=1M 2>/dev/null >"$1"; }
