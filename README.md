# dotconfig

Personal configs. Nothing fancy, just what works.

## What's in here

- **[nvim/](nvim/)** — Neovim config on the built-in `vim.pack`, LSP completion and undotree
  (a submodule: [remifan/nvimconf](https://github.com/remifan/nvimconf)). See its README.
- **.tmux.conf** — tmux with vi keys, mouse, OSC52 clipboard, kitty/ghostty features and tpm plugins.
  Windows running a coding agent are named after its session, and **Ctrl-b a** lists the agents of all sessions.
  With the notify plugin below, Claude Code tabs turn yellow when it needs you and green when it's finished, until
  you visit them.
- **[kitty/](kitty/)** — kitty config, with tab colours per SSH target.
- **[claude/notify/](claude/notify/)** — Claude Code plugin: tab colour and desktop notification with a short brief,
  as soon as Claude finishes or asks for permission.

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
```

The notifications use OSC 777, which kitty and Ghostty support. Inside tmux they need 3.4 or later and
`allow-passthrough all`, set in `.tmux.conf`. Turn off **Local notifications** in Claude Code's `/config`, or its
built-in notifier may send a second one later.

Open nvim: `vim.pack` installs the plugins, then a picker asks which language servers to install.

In a clone made without `--recursive`, fetch the Neovim config with
`git submodule update --init`. `:ConfigUpdate` in Neovim pulls the latest config.
