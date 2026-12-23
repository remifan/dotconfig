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
The first launch opens one tab per host. Selecting an open session focuses it.
New SSH connections may ask for authentication. Use **Cmd+/** for the shortcut list.

| After Cmd+D | Action |
| --- | --- |
| O | Choose a saved session from `~/.config/kitty/sessions/` |
| P | Save the current macOS window under a name, then review the session file |
| R | Retry all waiting managed tabs in this Kitty instance, including paused tabs |
| X | Confirm closing the current saved session. Other sessions stay open |

## What happens after a disconnect

Each managed tab runs OpenSSH and attaches to the named tmux session with
`tmux new-session -A -s main`. If the name is missing, tmux creates a fresh session.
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

**P** saves the current window, including managed tabs and layouts. A plain shell
running a manually typed SSH command saves as a shell. This avoids automatically
replaying arbitrary foreground commands. Use the launch line above for automatic
reconnection. Review saved commands before reopening them. Only open session
files you trust.

These shortcuts leave your regular SSH, tmux and Kitty startup settings alone.
