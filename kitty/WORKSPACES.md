# SSH workspaces in Kitty

For a new setup, copy the [example](Work.kitty-session.example) from the
repository root. The command leaves any existing Work file untouched.

```sh
mkdir -p ~/.config/kitty/sessions
cp -n kitty/Work.kitty-session.example ~/.config/kitty/sessions/Work.kitty-session
```

Replace `server-a` and `server-b` in the copy with your SSH aliases. Change
`main` to the tmux session name you use on each host. Saved sessions stay local.

Press **Cmd+D**, release both keys, then press **O** and select **Work**.
Pause after **Cmd+D** for a short guide to the available keys.
The first launch opens one tab per host. Selecting an open session focuses it.
New SSH connections may ask for authentication. Use **Cmd+/** for the shortcut list.

| After Cmd+D | Action |
| --- | --- |
| O | Manage saved workspaces in `~/.config/kitty/sessions/` |
| P | Choose tabs from the current macOS window to save |
| N | Quick Open for local, SSH and tmux tabs |
| Shift+P | Save the whole window with Kitty's built-in layout saver |
| R | Retry all waiting managed tabs in this Kitty instance, including paused tabs |
| X | Confirm closing the current saved session. Other sessions stay open |

## Manage workspaces

Press **Cmd+D**, then **O**. Use **↑/↓** or **J/K** to choose a workspace.
The list shows saved tab counts, recognized SSH hosts and which workspaces
are open in this instance. The preview shows the selected workspace's named
tabs. Backup files stay hidden. Edit the manager's palette in
`~/.config/kitty/workspace-colors.conf` and reopen the menu to see changes.
Other terminal windows keep their own colors.

- **Enter** opens the workspace or focuses it in this Kitty instance.
- **R** renames the saved file. Use **Ctrl+U** to clear the old name, type
  the new name without the extension and press **Enter**. Existing files
  cannot be overwritten.
- **D** shows the selected filename. Press **Y** to move it to macOS Trash
  or **Esc** to cancel. This uses the built-in `trash` command on macOS 15
  and later. If it fails, the manager will not permanently delete the file.
- **Esc** closes the manager.

Renaming or trashing a file leaves live tabs, remote tmux sessions and
existing backups alone. Open tabs keep their original workspace name until
reopened. **Cmd+D**, then **X** closes live workspace tabs and keeps the file.

## Quick Open

Press **Cmd+D**, release both keys, then press **N**. Start typing, use **↑/↓**
or **Ctrl+P/Ctrl+N** to move, and press **Enter** to focus or open a tab.
**Tab** marks multiple results. **Ctrl+U** clears the query while keeping marks.
**Ctrl+G** clears all marks while keeping the query. The hints at the bottom
change as you type, mark results or review a save. Check the label next to
**Enter** to see what will happen to the current selection.
**Esc** cancels. Opening tabs leaves the workspace file unchanged.

| Input | Action |
| --- | --- |
| `bui` | Fuzzy search for `build` on the current host |
| `server-a build` | Search that host or specify an existing tmux session |
| `ssh -t server-a tmux a -t build` | Attach to that exact session |
| `tmux a -t build` | Attach using the inferred host |
| `ssh server-a` | Plain SSH with reconnect, without tmux |
| `new server-a research` | Explicitly allow creating a missing tmux session |
| `~/Workspace`, an absolute path or `local` | Open a local directory or home |
| `!git status` | Run a one-time command in a local login zsh tab |

The first choice of host is the active tab. A workspace with a single host
provides the fallback. If multiple hosts are possible, type the SSH alias and
press **Ctrl+R** to browse its sessions. **Ctrl+R** with an empty query refreshes
the current host. For a new alias absent from SSH config, use this lookup first
or type the full SSH command from the table. Other search text is never evaluated
as shell code. **Enter** uses marked results if any, otherwise the highlighted row.

The picker queries only the inferred or explicitly refreshed host using
`tmux list-sessions` over noninteractive SSH. It requires a known host key and
disables agent forwarding for discovery. Open tabs, recent destinations,
cached session names and optional zoxide results are searchable during refresh.
The local cache lives in `~/.cache/kitty-workspaces/quick-open/`. The picker
matches host and session name, SSH alias or local path across single-pane tabs
in the same Kitty instance. Select **Focus** to return to an existing tab.

**!** always runs locally in the current local shell's directory, or your Mac
home directory from an SSH tab. The command runs only on **Enter** and the tab
returns to a local shell when it finishes. Quick Open does not store the command
in its history or workspace files. To run a remote command explicitly, use
`!ssh server-a uptime`. Pasting does not submit the command.

## Choose tabs to save

In Quick Open press **Ctrl+S** to review the chosen destinations before
opening them. Press **Space** to include or exclude tabs, then **Enter** to
review and **Enter** again to save. Any checked new tabs open after saving.
Recognized saved destinations without a live tab are marked **Saved**.
Keep them checked to preserve them for the next launch.

If you already connected with `ssh server-a` and typed `tmux a -t build` remotely,
press **Cmd+D**, then **P** from that tab. Check the workspace name at the top.
Press **Enter** to review. For an unrecognized SSH destination, the picker
lists tmux sessions on the detected host and offers **Plain SSH** at the top.
Type a few letters such as `bui` to filter, use **↑/↓** to move and press
**Enter** to choose. **Tab** completes the highlighted name. **Ctrl+U** clears
the filter, **Ctrl+R** refreshes the list and **Esc** returns without choosing.
You can also change the choice with **E**. If the lookup fails, enter the full
session name manually. An unverified name is saved for attachment only.
Review the updated selection before confirming the save. Your live SSH tab
stays connected. Automatic retries start when you reopen the saved workspace.

Use **↑/↓** or **J/K** to move, **Space** to toggle, **A** for all or none,
**N** to add more tabs, **E** to edit an SSH target, and **W** to save under
another name. Press **Enter** to review and **Enter** again to confirm.
**Esc** backs out. Only checked tabs go into the file, in list order. Unchecked
tabs stay open. The previous file is kept as `NAME.kitty-session.bak`.

The picker saves one terminal per tab. Local shells reopen in their directory.
It does not replay shell history, custom commands, layouts or docks. Use
**Cmd+D**, then **Shift+P** when you need the full window layout.

## What happens after a disconnect

By default, each managed tab runs OpenSSH and attaches to the named tmux session with
`tmux new-session -A -s main`. If the name is missing, tmux creates a fresh session.
To require an existing session, put `--attach-only` before the SSH alias, as in
`ssh-workspace.py --attach-only server-a main`. This runs `tmux attach-session -t =main`.
The remote machine must have tmux available to noninteractive SSH commands.
Your work survives a network drop as long as the remote tmux server stays alive.
A host reboot can end the remote session.

SSH checks an idle connection every 15 seconds, with three missed replies allowed.
On recognized network failures, the tab retries after 2, 4, 8, 16, 32, then 60 seconds.
During the wait, press **Enter** to retry now, **p** to pause, or **q** to close that tab.
After a failed login, host-key problem or other command error, automatic retries stop.
After a normal detach (usually **Ctrl+B**, then **D**), only **Enter** in that tab
will reconnect it. **Cmd+D**, then **R** skips live connections and normal detaches.

## Change hosts or add another workspace

Edit `sessions/Work.kitty-session` or duplicate it under a different name ending in
`.kitty-session`. Use one pair of lines per host. Keep `focus_tab 0` at the end.

```
new_tab example
launch --cwd=$HOME /usr/bin/python3 .config/kitty/ssh-workspace.py example main
```

Replace the first `example` with a tab title, the second with an SSH alias or
`user@host`, and `main` with your remote tmux session name. Use simple names with
letters, numbers, underscores or hyphens. Put port and jump host settings in
`~/.ssh/config`. Changes take effect on the next fresh launch of the session.

**Shift+P** saves the current window, including managed tabs and layouts. A plain shell
running a manually typed SSH command saves as a shell. This avoids automatically
replaying arbitrary foreground commands. Use the launch line above for automatic
reconnection. Review saved commands before reopening them. Only open session
files you trust.

These shortcuts leave your regular SSH, tmux and Kitty startup settings alone.
