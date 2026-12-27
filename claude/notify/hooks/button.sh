#!/bin/sh
# Move a light over the "+2" in the corner, like that of the bubble, in every kitty that
# shows it. It is a picture behind the text, above the label's own colour. .tmux.conf
# runs this whenever the label may have changed.
exec </dev/null 2>/dev/null
. "${0%/*}/picture.sh"
image=7756 tint=38 # (Weaker than in the bubble, as the text is at the bright end.)

# Again until nothing has changed meanwhile, as several of these can run at once.
for _ in 1 2 3 4 5; do
    # <tty>,<since when>,<columns>,<cell width>,<cell height>,<text width>,<style>
    wanted=$(tmux list-clients -f '#{&&:#{m:*kitty*,#{client_termname}},#{E:@more}}' -F "#{client_tty},#{client_created},\
#{client_width},#{client_cell_width},#{client_cell_height},#{w:#{E:@more}},#{E:@more-style}")
    shown=$(tmux show-options -gqv @button-shown)
    [ "$wanted" != "$shown" ] || break

    # Remove it where the label is gone.
    tmux list-clients -F '#{client_tty},#{client_created},' | while read -r client; do
        case $shown in *"$client"*) ;; *) continue ;; esac
        case $wanted in *"$client"*) ;; *) hide $image >"${client%%,*}" & ;; esac
    done

    last=
    while IFS=, read -r tty since total cw ch columns style; do
        case "
$shown
" in *"
$tty,$since,$total,$cw,$ch,$columns,$style
"*) continue ;; esac
        [ "${cw:-0}" -gt 0 ] && [ "${ch:-0}" -gt 0 ] || continue
        if [ "$last" != "$total $cw $ch $columns $style" ]; then
            last="$total $cw $ch $columns $style"
            fg=${style#*fg=} bg=${style#*bg=}
            fg=${fg%%,*} bg=${bg%%,*} w=$(((columns + 2) * cw))
            box ${w}x$ch 0 0 $((w - 1)) $((ch - 1))
            # (A space before and after the text, and one after the label.)
            codes=$(show $image $((total - columns - 2)) -1 $((w / 3)) 12 3000)
        fi
        printf %s "$codes" | send "$tty" & # (A dead connection must not hold up the others.)
    done <<EOF
$wanted
EOF
    tmux set-option -g @button-shown "$wanted"
done
