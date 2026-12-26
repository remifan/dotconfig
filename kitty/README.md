# Kitty on macOS

Tested with Kitty 0.51.1 and zsh. Press **Cmd+/** to see the shortcuts in a
floating window. Press **Esc** or **q** to dismiss it.

## Setup

From the repository root, copy the files below into a fresh installation.
Back up any existing files first. The SSH workspaces use macOS
`/usr/bin/python3` (Python 3.8 or newer), OpenSSH and tmux on each remote host.

```sh
mkdir -p ~/.config/kitty/sessions
cp kitty/kitty.conf kitty/shortcuts.zsh kitty/ssh-tab-color.sh \
   kitty/release-mouse.py kitty/workspace.py kitty/ssh-workspace.py \
   kitty/workspace-picker.py kitty/quick_open.py kitty/prefix-hints.py \
   kitty/workspace_menu.py kitty/workspace-colors.conf kitty/paste-files.py \
   ~/.config/kitty/
```

Add this line once to `~/.zshrc` and start a new shell.

```zsh
source ~/.config/kitty/ssh-tab-color.sh
```

The tab color hook uses `kitten @ set-tab-color`. This config keeps
[`allow_remote_control yes`](https://sw.kovidgoyal.net/kitty/conf/#opt-kitty.allow_remote_control),
which allows programs running in the terminal, including over SSH, to read and
control other Kitty windows. Use it only with hosts and programs you trust.

## Windows and workspaces

Press **Cmd+D**, release both keys and pause for 0.4 seconds to see the
available keys. Press one to act or **Esc** to cancel. If you already know
the key, press it immediately to skip the panel.

| Key | Action |
| --- | --- |
| D / W / A | Dock a shell below this tab, beside this pane, or on the left across all tabs |
| V / S / Z | Split right, split below, or toggle zoom |
| H / J / K / L | Focus left, down, up, or right. Hold Shift to move a pane |
| Space | Return to the previously focused pane |
| O / P | Manage workspaces or choose tabs to save |
| N / Shift+P | Quick Open or save the entire window |
| R / X | Retry disconnected hosts or confirm closing the current workspace |

**Cmd+Option+Arrow** changes focus directly. **Cmd+R** resizes the focused
pane or dock. **Cmd+Shift+D** closes it. If mouse movement starts typing
escape codes after an SSH disconnect, press **Cmd+Shift+R** to stop the
reports while keeping the screen and scrollback.

Quick Open accepts tmux names, SSH aliases, local directories and one-time
local commands prefixed with `!`. Use **Tab** to mark results, **Enter** to open,
or **Ctrl+S** to review a workspace save.

See [SSH workspaces](WORKSPACES.md) for multi-host setup and retry controls.

## Pasting images and files over SSH

**Cmd+Shift+V** pastes the image on the Mac's clipboard, or the files copied in
Finder (PDFs, text, images, ...), as file paths. In an SSH pane they are first
copied to a new folder in `/tmp` on that host, so Claude Code and other programs
there can open them, also inside tmux. Only your user can read the folder.

Special characters in file names become `_`. HEIC photos are converted to JPEG,
TIFF and BMP images to PNG. Folders are left out. If it takes longer than a
second, the pane shows the progress, and **Esc** cancels.

Each paste also deletes your earlier paste folders on that host once they are a
week old. Copy a file elsewhere to keep it.

It opens a second SSH connection, which must work without asking for a password
(keys, an agent or Tailscale SSH). For an SSH session started from within another
one, the files go to the first host. Mosh, and SSH inside a tmux on the Mac, are
not supported.

## SSH tab colors

This setup makes Kitty tab background colors change based on SSH target.

- Local shell prompt: tab colors reset to theme defaults.
- `ssh` / `mosh` session: tab gets a deterministic color based on remote target.

The hook uses a 32-bit FNV-1a hash to spread similar hostnames around the
color wheel. Inactive tabs use a lighter shade of the same color.

## Bash Hook (not yet verified)

Status: not yet verified on this machine.

Add this to `~/.bashrc`:

```bash
# >>> codex kitty ssh tab color (bash) >>>
if [[ -n "$KITTY_WINDOW_ID" ]]; then
  __codex_last_command=""

  _codex_kitty_extract_remote_target_bash() {
    local cmd="$1" token expect_arg=0 first=1
    local -a words

    # Simple split (does not fully preserve complex shell quoting)
    read -r -a words <<< "$cmd"
    [[ ${#words[@]} -eq 0 ]] && return 1

    case "${words[0]}" in
      ssh|mosh) ;;
      *) return 1 ;;
    esac

    for token in "${words[@]:1}"; do
      if [[ $expect_arg -eq 1 ]]; then
        expect_arg=0
        continue
      fi

      [[ "$token" == "--" ]] && continue

      if [[ "$token" == -* ]]; then
        case "$token" in
          --*=*) continue ;;
          -B|-b|-c|-D|-E|-e|-F|-I|-i|-J|-L|-l|-m|-O|-o|-p|-Q|-R|-S|-W|-w|--ssh|--predict|--family|--port)
            expect_arg=1
            ;;
        esac
        continue
      fi

      printf '%s\n' "$token"
      return 0
    done

    return 1
  }

  _codex_kitty_hash_u32_bash() {
    local input="$1" i ch ord h=2166136261
    for (( i=0; i<${#input}; i++ )); do
      ch=${input:i:1}
      printf -v ord '%d' "'$ch"
      h=$(( (h ^ ord) * 16777619 ))
      h=$(( h & 0xffffffff ))
    done
    printf '%s\n' "$h"
  }

  _codex_kitty_hsv_to_rgb_bash() {
    local h="$1" s="$2" v="$3"
    local sector remainder p q t r g b

    sector=$(( h / 60 ))
    remainder=$(( ((h % 60) * 255) / 60 ))
    p=$(( (v * (255 - s)) / 255 ))
    q=$(( (v * (255 - ((s * remainder) / 255))) / 255 ))
    t=$(( (v * (255 - ((s * (255 - remainder)) / 255))) / 255 ))

    case "$sector" in
      0) r=$v; g=$t; b=$p ;;
      1) r=$q; g=$v; b=$p ;;
      2) r=$p; g=$v; b=$t ;;
      3) r=$p; g=$q; b=$v ;;
      4) r=$t; g=$p; b=$v ;;
      *) r=$v; g=$p; b=$q ;;
    esac

    printf '%s %s %s\n' "$r" "$g" "$b"
  }

  _codex_kitty_ssh_tab_debug_preexec() {
    __codex_last_command="$BASH_COMMAND"
  }

  _codex_kitty_ssh_tab_precmd() {
    local target hash h hue sat val r g b ir ig ib active_bg inactive_bg
    local -a rgb

    target="$(_codex_kitty_extract_remote_target_bash "$__codex_last_command")"
    if [[ $? -ne 0 ]]; then
      kitten @ set-tab-color --match "window_id:${KITTY_WINDOW_ID}" active_bg=NONE inactive_bg=NONE >/dev/null 2>&1
      return
    fi

    hash="$(_codex_kitty_hash_u32_bash "$target")"
    h=$hash

    hue=$(( h % 360 ))
    sat=$(( 210 + ((h >> 9) % 36) ))
    val=$(( 180 + ((h >> 15) % 48) ))
    read -r r g b < <(_codex_kitty_hsv_to_rgb_bash "$hue" "$sat" "$val")

    ir=$((r + 22)); (( ir > 255 )) && ir=255
    ig=$((g + 22)); (( ig > 255 )) && ig=255
    ib=$((b + 22)); (( ib > 255 )) && ib=255

    printf -v active_bg '#%02X%02X%02X' "$r" "$g" "$b"
    printf -v inactive_bg '#%02X%02X%02X' "$ir" "$ig" "$ib"

    kitten @ set-tab-color \
      --match "window_id:${KITTY_WINDOW_ID}" \
      active_bg="$active_bg" \
      inactive_bg="$inactive_bg" \
      >/dev/null 2>&1
  }

  trap '_codex_kitty_ssh_tab_debug_preexec' DEBUG
  PROMPT_COMMAND="_codex_kitty_ssh_tab_precmd${PROMPT_COMMAND:+;$PROMPT_COMMAND}"
fi
# <<< codex kitty ssh tab color (bash) <<<
```

Reload shell:

```bash
source ~/.bashrc
```

## Notes

- Works only in Kitty because it uses `kitten @ set-tab-color`.
- Requires being in a real Kitty window (`KITTY_WINDOW_ID` set).
- For non-`ssh` / non-`mosh` commands, color is reset to defaults.
- At each local Kitty prompt, zsh disables mouse and focus reporting before
  changing the tab color. This also covers connections launched through aliases,
  wrappers and `kitten ssh`. Managed workspace tabs do the same when SSH exits.
- If moving the mouse still types characters, press **Cmd+Shift+R** in that
  pane. This only disables mouse and focus reporting. It leaves the screen,
  scrollback and command line intact. Use **Ctrl+U** if you want to discard
  the text already typed to the left of the cursor at a zsh prompt.
- To load an updated prompt hook in a running local zsh, run
  `source ~/.config/kitty/ssh-tab-color.sh`. A new shell loads it automatically.
