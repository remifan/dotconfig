# dotconfig

Personal configs. Nothing fancy, just what works.

## What's in here

- **[nvim/](nvim/)** — Neovim config on the built-in `vim.pack`, LSP completion and undotree
  (a submodule: [remifan/nvimconf](https://github.com/remifan/nvimconf)). See its README.
- **.tmux.conf** — tmux with vi keys, mouse, OSC52 clipboard, kitty/ghostty features and tpm plugins.
- **[kitty/](kitty/)** — kitty config, with tab colours per SSH target.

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
```

Open nvim: `vim.pack` installs the plugins, then a picker asks which language servers to install.

In a clone made without `--recursive`, fetch the Neovim config with
`git submodule update --init`. `:ConfigUpdate` in Neovim pulls the latest config.
