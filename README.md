# dotconfig

Personal configs. Nothing fancy, just what works.

## What's in here

- **[nvim/](nvim/)** — Neovim config on the built-in `vim.pack`, LSP completion and undotree
  (a submodule: [remifan/nvimconf](https://github.com/remifan/nvimconf)). See its README.
- **[.tmux.conf](.tmux.conf)** — tmux with vi keys, mouse, OSC52 clipboard, kitty/ghostty features and tpm plugins, and
  a way to [keep track of many coding agents](#coding-agents-in-tmux).
- **[tmux/](tmux/)** — the scripts behind that: the search, the wall, the labels and the bubble. The search
  covers every window, whatever runs in it, and the wall those with a coding agent.
- **[kitty/](kitty/)** — kitty config for the Mac, with tab colours per SSH target. See its README.
- **[claude/notify/](claude/notify/)** — Claude Code plugin with the hooks that say when Claude has finished, failed or
  needs you.
- **[codex/](codex/)** — the same for Codex, in tmux.

## Coding agents in tmux

Windows running a coding agent (Claude Code, Codex, OpenCode, agy, pi, omp) are named after its session. Claude
Code and Codex also report from every session, even if no terminal shows it, so one terminal per host is enough.

| Key | |
|---|---|
| **Ctrl-b f** | Search all sessions and windows by typing, whatever runs in them, with a live preview |
| **Ctrl-b v** | Watch all agents on one screen |
| **Ctrl-b s** | List the sessions, the last used first: **Enter** goes back to the previous one, a digit or letter to its line |
| **Ctrl-b #** | Go straight back to the previous session |

### Colours

Claude Code and Codex mark their tab until you visit it:

| Colour | |
|---|---|
| Yellow | It needs you: a permission, a question, a usage limit |
| Red | It has stopped with an API error, such as a lost connection |
| Green | It has finished |

For other sessions, labels in the top right corner show the same: up to three, then **+2** for two more. Click a label to
jump there. Click **+2**, or right-click any label, for a menu of all agents that wait, with their messages. Everywhere,
those that need you come first, then those that failed, then the latest that has finished.

### Notifications

- **In kitty**, a bubble with a short brief appears in the top right corner for 15 seconds (`set -g @bubble-seconds 30`
  in tmux changes that), then turns into the label. Some prompts are blocked if you don't answer in time: their bubble
  says until when, and stays that long.
- **While you are in another app**, you also get a single desktop notification. It lists all agents that wait, and goes
  away when you come back.
- **A click** on either jumps to the agent: in the kitty tab that already shows its session, or in this one if there is
  none. That tab also gets kitty's 🔔, so you can find it without a click.

### Search: Ctrl-b f

The previous session comes first, the ones before it follow in fading colours, and at the top are the agents that wait for
you. The list is live, too: if an agent finishes or needs you meanwhile, it shows.

- Type a name, or a state, such as `needs`. **Enter** or a click goes there, **Esc** closes it.
- **Tab** selects the next agent that waits, **Shift-Tab** the one before.
- The wheel or **Shift-Up**/**Shift-Down** scrolls the preview.

### Wall: Ctrl-b v

Each agent has a tile with the live end of its screen, and a thin frame while it works.

- Click a tile to go there, or use the arrows and **Enter**, or its digit or letter. **q** goes back.
- **/** filters while you type, by program, session, name and state: `claude`, `codex report`, `working`, `!palace`.
  **Enter** keeps the filter, **Esc** shows all again.
- **v** switches between all agents, those that wait for you, and those you marked with **Space** or a right click.

## Setup

```bash
git clone --recursive https://github.com/remifan/dotconfig ~/Workspace/dotconfig
cd ~/Workspace/dotconfig

# Neovim (a link, so edits land in the repo)
ln -s "$PWD/nvim" ~/.config/nvim

# tmux (a link, too: it finds the scripts in tmux/ next to the real file)
ln -s "$PWD/.tmux.conf" ~/.tmux.conf
git clone https://github.com/tmux-plugins/tpm ~/.tmux/plugins/tpm
# then prefix + I to install plugins

# Claude Code notifications (a link for the same reason, loaded by new sessions or /reload-plugins)
mkdir -p ~/.claude/skills
ln -s "$PWD/claude/notify" ~/.claude/skills/notify

# The same for Codex, in tmux (uses the scripts linked above). Codex asks you to trust the hooks.
ln -s "$PWD/codex/hooks.json" ~/.codex/hooks.json
# and in ~/.codex/config.toml, so that the hooks find the pane and Codex doesn't notify as well:
#   [tui]
#   terminal_title = ["activity", "thread-name", "project-name", "thread-id"]
#   notifications = false
```

These need the links above, and some programs on the host where tmux runs:

| For | Needs |
|---|---|
| Notifications and colours | the hooks for Claude Code or Codex, `jq`, and tmux 3.4 or later |
| The bubble | kitty with `allow_remote_control`, and ImageMagick with Pango (`convert -list format \| grep PANGO`) |
| **Ctrl-b f** | fzf 0.71 or later (Ubuntu 22.04 has 0.29), and Python 3 |
| **Ctrl-b v** | Python 3 |

Without the bubble you get desktop notifications: OSC 99 in kitty, and OSC 777, one for each event, elsewhere. Turn off
**Local notifications** in Claude Code's `/config`, or its built-in notifier may send a second one later.

Codex runs no hook when a turn fails, so each prompt starts a small watcher in tmux, which reads that from the file of the
session.

Open nvim: `vim.pack` installs the plugins, then a picker asks which language servers to install.

In a clone made without `--recursive`, fetch the Neovim config with
`git submodule update --init`. `:ConfigUpdate` in Neovim pulls the latest config.
