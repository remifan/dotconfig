# dotconfig

Personal configs. Nothing fancy, just what works.

## What's in here

- **[nvim/](nvim/)** — Neovim config on the built-in `vim.pack`, LSP completion and undotree
  (a submodule: [remifan/nvimconf](https://github.com/remifan/nvimconf)). See its README.
- **.tmux.conf** — tmux with vi keys, mouse, OSC52 clipboard, kitty/ghostty features and tpm plugins.
  Windows running a coding agent are named after its session. **Ctrl-b f** opens a popup to search all sessions and
  agents by typing (a name, or a state, such as `needs`), with a live preview (scroll it with the wheel or
  **Shift-Up**/**Shift-Down**) and, at the top, the agents that wait for you. **Tab** selects the next one of these, and
  **Shift-Tab** the one before. If one finishes or needs you while the popup is open, that shows there at once. The
  previous session comes first and is highlighted, the ones before it follow in fading colours, and the choice opens in
  the kitty tab that shows it. (Needs fzf 0.71 or later, Python 3, and the notify plugin below.) **Ctrl-b #** goes straight
  back to the previous session. **Ctrl-b s** lists the sessions, the last used first: **Enter** goes back to the previous
  one, and the digit or letter in front of a line goes there.
  **Ctrl-b v** shows all agents on one screen, each in a tile with the live end of its screen, in the colours below, and
  with a thin frame while the agent works. Click
  a tile to go there (or arrows and **Enter**, or its digit or letter), **Space** or a right click marks it, **v** switches
  between all agents, those that wait for you, and those you marked, and **q** goes back. **/** filters them while you type,
  by program, session, name and state (`claude`, `codex report`, `working`, `!palace`): **Enter** keeps that, **Esc** shows
  all again. The hints in the last line can be clicked, too. (Needs Python 3 and the notify plugin.)
  With the notify plugin below, Claude Code and Codex tabs turn yellow when they need you, red when they have stopped with an
  API error, and green when they're finished, until you visit them. For other sessions, labels in the top right corner show the same: up to three, then **+2** for two
  more (in kitty they look like small bubbles). Click a label to jump there; click **+2**, or right-click any label, for a
  menu of all agents that wait, with their messages: first those that need you, then those that failed, then the latest
  that has finished.
- **[kitty/](kitty/)** — kitty config, with tab colours per SSH target.
- **[claude/notify/](claude/notify/)** — Claude Code plugin: tab colour and notification with a short brief, as soon
  as Claude finishes, needs you (a permission, a question, a usage limit), or stops with an API error, such as a lost
  connection. In tmux it covers every session, also those that no terminal shows, so
  one kitty tab per host is enough. In kitty you get a bubble in the top right corner, for 15 seconds (`set -g
  @bubble-seconds 30` in tmux changes that). Then it turns into the label in the corner. Some prompts are blocked if you
  don't answer in time: their bubble says until when, and stays that long. While you are in another app,
  you also get a single desktop notification, which lists all agents that wait and goes away when you come back. A
  click on either jumps to the agent: in the kitty tab that already shows its session (this needs
  `allow_remote_control`; if that tab doesn't answer, you can choose), or in this one if there is none. That tab also
  gets kitty's 🔔, so you can find it without a click.

- **[codex/](codex/)** — hooks that give Codex the same notifications and tab colours, in tmux. Codex runs no
  hook when a turn fails, so each prompt starts a small watcher in tmux, which reads that from the file of the session.

## Setup

```bash
git clone --recursive https://github.com/remifan/dotconfig ~/Workspace/dotconfig
cd ~/Workspace/dotconfig

# Neovim (a link, so edits land in the repo)
ln -s "$PWD/nvim" ~/.config/nvim

# tmux
ln -s "$PWD/.tmux.conf" ~/.tmux.conf
git clone https://github.com/tmux-plugins/tpm ~/.tmux/plugins/tpm
# then prefix + I to install plugins

# Claude Code notifications (a link, loaded by new sessions or /reload-plugins; needs jq)
mkdir -p ~/.claude/skills
ln -s "$PWD/claude/notify" ~/.claude/skills/notify

# The same for Codex, in tmux (uses the scripts linked above). Codex asks you to trust the hooks.
ln -s "$PWD/codex/hooks.json" ~/.codex/hooks.json
# and in ~/.codex/config.toml, so that the hooks find the pane and Codex doesn't notify as well:
#   [tui]
#   terminal_title = ["activity", "thread-name", "project-name", "thread-id"]
#   notifications = false
```

The bubble needs kitty, tmux, and ImageMagick with Pango (`convert -list format | grep PANGO`) on the host. Otherwise
you get desktop notifications (OSC 99 in kitty, OSC 777, one for each event, elsewhere). Inside tmux they need 3.4 or later. Turn off
**Local notifications** in Claude Code's `/config`, or its built-in notifier may send a second one later.

Open nvim: `vim.pack` installs the plugins, then a picker asks which language servers to install.

In a clone made without `--recursive`, fetch the Neovim config with
`git submodule update --init`. `:ConfigUpdate` in Neovim pulls the latest config.
